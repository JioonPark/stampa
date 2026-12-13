# 퀼트 패턴 스탬프 생성기

형태와 치수를 입력하면 3D 프린팅용 퀼트 스탬프 STP/STL 파일을 생성한다.

## 파일 구성

| 경로 | 내용 |
|---|---|
| `stamp_gen.py` | 형상 생성 엔진 (CadQuery). CLI 단독 실행 가능 |
| `app.py` | 생성 API (FastAPI) |
| `static/index.html` | 입력 화면 + 3D 미리보기 (Three.js) |
| `test_app.py` | API 스모크 테스트 (`pip install -r requirements-dev.txt && pytest`) |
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
```

## 환경 변수

| 변수 | 기본값 | 설명 |
|---|---|---|
| `PORT` | 8765 | 지정하면 브라우저 자동 실행 안 함 (서버 모드) |
| `HOST` | 127.0.0.1 | `python app.py` 실행 시에만 사용 (컨테이너는 0.0.0.0 고정) |

## API

- `GET /` 입력 화면
- `GET /healthz` 상태 확인 (`ok`)
- `POST /make` (form-urlencoded) `shape`, `a`, `b`(직사각형/직각삼각형), `fmt`(stp|stl) -> 파일 다운로드
  - 치수 범위 0 초과 500mm 이하, 잘못된 입력은 400
  - 화면의 3D 미리보기는 `fmt=stl` 결과를 Three.js로 표시

## Cloud Run 배포 (GCP `stampa-517312`, 본인만 접근)

회사 gcloud 기본 설정과 분리된 `stampa` 설정을 사용한다.

```
gcloud config configurations activate stampa
gcloud beta run deploy stampa --source . --region us-central1 \
  --memory 2Gi --cpu 2 --concurrency 1 --min-instances 0 --max-instances 2 \
  --timeout 120 --no-allow-unauthenticated --iap
gcloud config configurations activate default   # 회사 설정으로 복귀
```

- 접근: Cloud Run IAP (Google 로그인). 접근 허용 계정 추가:
  `gcloud iap web add-iam-policy-binding --resource-type=cloud-run --service=stampa --region=us-central1 --member=user:<이메일> --role=roles/iap.httpsResourceAccessor`
- 비용: min 0 (유휴 0원), max 2 인스턴스 상한, Artifact Registry 최근 이미지 2개만 유지.
