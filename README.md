# 퀼트 패턴 스탬프 생성기

형태와 치수를 입력하면 3D 프린팅용 퀼트 스탬프 STP/STL 파일을 생성한다.

## 파일 구성

| 경로 | 내용 |
|---|---|
| `stamp_gen.py` | 형상 생성 엔진 (CadQuery). CLI 단독 실행 가능 |
| `app.py` | 웹 화면 + 생성 API (Python 표준 http.server) |
| `Dockerfile` | Cloud Run 배포용 이미지 |
| `requirements.txt` | Python 의존성 |
| `list.csv` | 일괄 생성 예시 |
| `run_local.bat` | Windows 로컬 실행 (더블클릭) |
| `reference/` | 사용자가 라이노로 만든 기준 파일 (치수 검증용, 배포 제외) |
| `samples/` | 현재 버전으로 생성한 결과 예시 (배포 제외) |
| `HANDOFF.md` | 설계 규칙, 검증 결과, 남은 작업 |

## 로컬 실행

```
pip install -r requirements.txt
python app.py                         # http://localhost:8765 자동 실행
python stamp_gen.py hexagon 22        # CLI 1개 생성 -> output/
python stamp_gen.py --csv list.csv    # 일괄 생성
python stamp_gen.py hexagon 22 --logo # 숫자 맞은편 면에 로고 홈
```

## 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `PORT` | 8765 | 지정하면 브라우저 자동 실행 안 함 (서버 모드) |
| `HOST` | 127.0.0.1 | 컨테이너에서는 0.0.0.0 |

## API

- `GET /` 입력 화면
- `GET /healthz` 상태 확인 (`ok`)
- `POST /make` (form-urlencoded) `shape`, `a`, `b`(직사각형/직각삼각형), `fmt`(stp|stl), `logo`(1이면 로고 홈) -> 파일 다운로드

## Cloud Run 배포 (예시)

```
gcloud run deploy quilt-stamp --source . --region asia-northeast3 \
  --memory 2Gi --cpu 2 --concurrency 1 --timeout 120
```

Docker 이미지는 아직 실제 빌드 테스트를 하지 않았다. HANDOFF.md의 남은 작업 참고.
