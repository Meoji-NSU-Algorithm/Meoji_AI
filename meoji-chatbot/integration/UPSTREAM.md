# 확인한 팀 소스 (2026-11-16)

- Backend: https://github.com/Meoji-NSU-Algorithm/Meoji_BE/tree/develop
- 확인한 develop HEAD: f2c00ec5174c82f440da295e37a247185fc31b63
- Frontend: https://github.com/Meoji-NSU-Algorithm/Meoji_FE/tree/main
- Meoji_BE main에는 README만 존재. develop에 실제 서비스 코드가 있음.
- .env.example의 API 주소는 127.0.0.1:5000. Docker 브랜치는 127.0.0.1:8000에 바인딩.
- 공개된 설정에서 운영 도메인이나 DB 접속 값은 확인되지 않음.
- 최신 원격 Layout.tsx/client.ts/app factory/행사 모델을 읽어 패치를 생성함.
- 기존 로컬 Merge_BE 사본의 실제 앱 팩토리·JWT·ORM을 격리된 SQLite DB로 통합 테스트함. 운영 MySQL에는 접속하지 않음.
