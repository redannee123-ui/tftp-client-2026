# MyTFTP - Python UDP TFTP Client

네트워크프로그래밍 기말과제 (2026. 11)  
Python Socket API(UDP)를 이용해 `tftpd-hpa` 서버와 통신하는 TFTP 클라이언트입니다.

## 주요 기능
- 파일 다운로드(`get`) 및 업로드(`put`) 지원
- IP 주소(`203.250.133.88`) 및 도메인 네임(`localhost`, `genie.pcu.ac.kr` 등) 지원
- 사용자 지정 포트 옵션(`-p` / `--port`, 기본값 `69`)
- `RRQ`, `WRQ`, `DATA`, `ACK` 타임아웃(1초) 및 최대 5회 재전송 처리
- TFTP 오류 처리 (`File not found`, `File already exists` 등)

## 설치 및 실행 방법
```bash
# 실행 권한 부여 및 명령어 등록
mkdir -p ~/bin
cp mytftp.py ~/bin/mytftp
chmod +x ~/bin/mytftp
export PATH="$HOME/bin:$PATH"
