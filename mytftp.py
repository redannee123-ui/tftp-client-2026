#!/usr/bin/env python3
import argparse
import os
import socket
from struct import pack
import sys

DEFAULT_PORT = 69
BLOCK_SIZE = 512
DEFAULT_TRANSFER_MODE = 'octet'
TIMEOUT = 1.0
MAX_TRY = 5

OPCODE = {'RRQ': 1, 'WRQ': 2, 'DATA': 3, 'ACK': 4, 'ERROR': 5}
ERROR_CODE = {
    0: "Not defined, see error message (if any).",
    1: "File not found.",
    2: "Access violation.",
    3: "Disk full or allocation exceeded.",
    4: "Illegal TFTP operation.",
    5: "Unknown transfer ID.",
    6: "File already exists.",
    7: "No such user."
}


def make_req_packet(opcode, filename, mode):
    fn_bytes = filename.encode('utf-8')
    mode_bytes = mode.encode('utf-8')
    fmt = f'>H{len(fn_bytes)}sB{len(mode_bytes)}sB'
    return pack(fmt, opcode, fn_bytes, 0, mode_bytes, 0)


def make_data_packet(block_num, data):
    fmt = f'>HH{len(data)}s'
    return pack(fmt, OPCODE['DATA'], block_num, data)


def make_ack_packet(block_num):
    return pack('>HH', OPCODE['ACK'], block_num)


def handle_error_packet(message):
    error_code = int.from_bytes(message[2:4], 'big')
    server_msg = message[4:-1].decode('utf-8', errors='ignore').strip()

    if error_code == 1:
        print(f"Error [1]: File not found. ({server_msg})" if server_msg else "Error [1]: File not found.")
    elif error_code == 6:
        print(f"Error [6]: File already exists. ({server_msg})" if server_msg else "Error [6]: File already exists.")
    else:
        desc = ERROR_CODE.get(error_code, "Unknown error.")
        print(f"Error [{error_code}]: {desc} {server_msg}".strip())


##################################################
# 파일 다운로드 (get)
##################################################
def do_download(server_ip, filename, port=DEFAULT_PORT, mode=DEFAULT_TRANSFER_MODE):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIMEOUT)

    initial_address = (server_ip, port)
    server_address = initial_address
    rrq_packet = make_req_packet(OPCODE['RRQ'], filename, mode)

    file = None
    expected_block = 1
    last_ack = 0

    try:
        sock.sendto(rrq_packet, initial_address)
        print(f"=> Send RRQ to {initial_address} (file: '{filename}')")

        while True:
            retry = 0
            while True:
                try:
                    message, new_address = sock.recvfrom(516)
                    break
                except socket.timeout:
                    retry += 1
                    if retry > MAX_TRY:
                        print(f"Error: No response from server after {MAX_TRY} tries.")
                        return
                    if last_ack == 0:
                        print(f"[Timeout] Retrying RRQ ({retry}/{MAX_TRY})...")
                        sock.sendto(rrq_packet, initial_address)
                    else:
                        print(f"[Timeout] Retrying ACK {last_ack} ({retry}/{MAX_TRY})...")
                        sock.sendto(make_ack_packet(last_ack), server_address)

            opcode = int.from_bytes(message[:2], 'big')

            if opcode == OPCODE['DATA']:
                server_address = new_address
                block_num = int.from_bytes(message[2:4], 'big')

                if block_num == expected_block:
                    if file is None:
                        file = open(filename, 'wb')

                    file_block = message[4:]
                    file.write(file_block)

                    sock.sendto(make_ack_packet(block_num), server_address)
                    print(f"<= DATA Block {block_num} ({len(file_block)}B) | => ACK {block_num}")

                    last_ack = block_num
                    expected_block = (expected_block + 1) % 65536

                    if len(file_block) < BLOCK_SIZE:
                        print(f"Download complete: '{filename}'")
                        break
                else:
                    sock.sendto(make_ack_packet(last_ack), server_address)

            elif opcode == OPCODE['ERROR']:
                handle_error_packet(message)
                break
            else:
                print(f"Error: Unexpected message type (opcode: {opcode}).")
                break
    finally:
        if file is not None:
            file.close()
        sock.close()


##################################################
# 파일 업로드 (put)
##################################################
def do_upload(server_ip, filename, port=DEFAULT_PORT, mode=DEFAULT_TRANSFER_MODE):
    if not os.path.isfile(filename):
        print(f"Error: Local file '{filename}' not found.")
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIMEOUT)

    initial_address = (server_ip, port)
    server_address = initial_address
    remote_name = os.path.basename(filename)
    wrq_packet = make_req_packet(OPCODE['WRQ'], remote_name, mode)

    try:
        retry = 0
        while True:
            sock.sendto(wrq_packet, initial_address)
            print(f"=> Send WRQ to {initial_address} (file: '{remote_name}')")
            try:
                message, new_address = sock.recvfrom(516)
                opcode = int.from_bytes(message[:2], 'big')

                if opcode == OPCODE['ACK']:
                    ack_num = int.from_bytes(message[2:4], 'big')
                    if ack_num == 0:
                        server_address = new_address
                        print(f"<= Received ACK 0 from {server_address}")
                        break
                elif opcode == OPCODE['ERROR']:
                    handle_error_packet(message)
                    return
                else:
                    print(f"Error: Unexpected message type (opcode: {opcode}).")
                    return
            except socket.timeout:
                retry += 1
                if retry > MAX_TRY:
                    print(f"Error: No response from server to WRQ after {MAX_TRY} tries.")
                    return
                print(f"[Timeout] Retrying WRQ ({retry}/{MAX_TRY})...")

        with open(filename, 'rb') as file:
            block_num = 1
            while True:
                data_chunk = file.read(BLOCK_SIZE)
                data_packet = make_data_packet(block_num, data_chunk)

                retry = 0
                while True:
                    sock.sendto(data_packet, server_address)
                    print(f"=> Sent DATA Block {block_num} ({len(data_chunk)}B)")
                    try:
                        message, _ = sock.recvfrom(516)
                        opcode = int.from_bytes(message[:2], 'big')

                        if opcode == OPCODE['ACK']:
                            ack_num = int.from_bytes(message[2:4], 'big')
                            if ack_num == block_num:
                                print(f"<= Received ACK {ack_num}")
                                break
                        elif opcode == OPCODE['ERROR']:
                            handle_error_packet(message)
                            return
                        else:
                            print(f"Error: Unexpected message type (opcode: {opcode}).")
                            return
                    except socket.timeout:
                        retry += 1
                        if retry > MAX_TRY:
                            print(f"Error: Timeout waiting for ACK {block_num} after {MAX_TRY} tries.")
                            return
                        print(f"[Timeout] Retrying DATA Block {block_num} ({retry}/{MAX_TRY})...")

                if len(data_chunk) < BLOCK_SIZE:
                    print(f"Upload complete: '{filename}'")
                    break

                block_num = (block_num + 1) % 65536
    finally:
        sock.close()


##################################################
# 메인 스레드
##################################################
if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog='mytftp', description='TFTP client program')
    parser.add_argument('host', help='Server IP address or domain name', type=str)
    parser.add_argument('-p', '--port', dest='port', type=int, default=DEFAULT_PORT)
    parser.add_argument('operation', help='get or put', type=str)
    parser.add_argument('filename', help='name of file to transfer', type=str)
    args = parser.parse_args()

    try:
        server_ip = socket.gethostbyname(args.host)
    except socket.gaierror:
        print(f"Error: Cannot resolve host '{args.host}'.")
        sys.exit(1)

    operation = args.operation.lower()
    if operation == 'get':
        do_download(server_ip, args.filename, args.port)
    elif operation == 'put':
        do_upload(server_ip, args.filename, args.port)
    else:
        print(f"Error: Invalid operation '{args.operation}'. Use 'get' or 'put'.")
        sys.exit(1)
