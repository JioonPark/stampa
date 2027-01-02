# 퀼트 패턴 스탬프 생성기

형태와 치수를 입력하면 3D 프린팅용 퀼트 스탬프 STP/STL 파일을 생성한다.

## 파일 구성

| 경로 | 내용 |
|---|---|
| `stamp_gen.py` | 형상 생성 엔진 (CadQuery). CLI 단독 실행 가능 |
| `stampa_logo.json` | 찍는 면에 들어가는 "Stampa." 로고 윤곽 (mm, 0.4 노즐용) |
| `stampa_digits.json` | 찍는 면에 들어가는 사이즈 숫자(0~9, X, 점) 윤곽. 형식은 로고와 같음 |
| `make_glyphs.py` | 위 두 윤곽 파일을 만드는 한 줄 글씨체 생성기 (획 0.5mm, 0.4 노즐 + Arachne 용). 글자 모양을 바꿀 때만 실행 |
| `app.py` | 생성 API (FastAPI) |
| `static/index.html` | 입력 화면 + 3D 미리보기 (Three.js) |
| `test_app.py` | API 스모크 테스트 (`pip install -r requirements-dev.txt && pytest`) |
| `Dockerfile` | Cloud Run 배포용 이미지 |
| `deploy.sh` | Cloud Run 배포 (stampa-517312 / stampa / us-central1 고정) |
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
python stamp_gen.py hexagon 22 --logo # 옆면에 로고 홈
python stamp_gen.py hexagon 22 --side # 숫자를 찍는 면 대신 옆면에 돌출
```

## 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `PORT` | 8765 | 지정하면 브라우저 자동 실행 안 함 (서버 모드) |
| `HOST` | 127.0.0.1 | `python app.py` 실행 시에만 사용 (컨테이너는 0.0.0.0 고정) |

## API

- `GET /` 입력 화면
- `GET /healthz` 상태 확인 (`ok`)
- `POST /make` (form-urlencoded) `shape`, `a`, `b`(직사각형/직각삼각형), `fmt`(stp|stl), `logo`(1이면 로고 홈), `side`(1이면 숫자를 옆면에 돌출) -> 파일 다운로드
  - 모든 스탬프의 찍는 면 바닥에 "Stampa." 로고와, 그 맞은편에 사이즈 숫자가 들어감 (`side=1` 이면 숫자는 옆면에 돌출되고 찍는 면에는 로고만). STP 는 `body`(반투명 흰색)와 `logo`(로고+숫자, 검정) 파트로 나뉨
  - 응답 헤더 `X-Mark-Scale`: 로고 높이 / 4.2 (1=4.2mm, 0.81=3.4mm, 0=자리가 좁아 생략), `X-Size-Scale`: 사이즈 숫자 높이 / 4.2 (같은 뜻, 0.71=3.0mm)
  - 치수 범위 0 초과 500mm 이하, 잘못된 입력은 400
  - 화면의 3D 미리보기는 `fmt=stl` 결과를 Three.js로 표시

## Cloud Run 배포

```
./deploy.sh
```

배포 대상은 `deploy.sh`에 고정되어 있다: GCP 프로젝트 `stampa-517312`, 서비스 `stampa`, 리전 `us-central1` (IAP 로그인 뒤).
gcloud 전역 기본 프로젝트가 다른 프로젝트여도 상관없다. 직접 `gcloud run deploy`를 칠 때는 `--project stampa-517312 --region us-central1`을 꼭 붙인다.
리소스 설정(메모리/CPU/동시성 등)은 서비스에 저장된 값을 그대로 쓴다. 바꿀 때만 `./deploy.sh --memory 2Gi`처럼 옵션을 덧붙인다.

- 접근: Cloud Run IAP (Google 로그인). 접근 허용 계정 추가:
  `gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=stampa --region=us-central1 --project=stampa-517312 --member=user:<이메일> --role=roles/iap.httpsResourceAccessor`
- 비용: min 0 (유휴 0원), max 2 인스턴스 상한, Artifact Registry 최근 이미지 2개만 유지.
