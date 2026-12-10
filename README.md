# 2026 복지 사업안내·지침 모음

https://2026alljh.web.app

2026년 보건복지 분야 사업안내·지침을 한 곳에 모아, 문서마다 **① 본문 텍스트 → ② 원문(PDF/HWP)** 순서로 보여 주는 정적 사이트입니다.

- 전체 본문 검색(Pagefind), 분야별 목록, 쪽 번호 이동, 쪽별 원문 바로가기, 글자 크기 조절
- 글꼴: Freesentation(프리젠테이션)
- 텍스트는 원문에서 자동 추출한 것이므로 업무 판단은 반드시 원문으로 확인하세요.

## 다시 만들기

```bash
pip install pymupdf pyhwp
python scripts/catalog.py <원본 폴더>   # data/catalog.json
python scripts/extract.py                # data/text/*.json
python scripts/ocr.py d074               # 스캔본 OCR (Windows 한국어 OCR, extract.py 뒤에 다시 실행)
python scripts/build.py                  # public/
npx pagefind --site public --force-language en
FIREBASE_HOSTING_UPLOAD_CONCURRENCY=4 firebase deploy --only hosting:2026alljh   # 동시 업로드를 줄여야 끊기지 않음
```

## 지침 챗봇

모든 페이지 오른쪽 아래 "💬 지침에 물어보기" → `functions/main.py`(Firebase Functions, 서울 리전)의 `chat` 함수.
Claude(`claude-opus-5-5`)가 `search_docs`·`read_pages` 도구로 `functions/index.db`(SQLite FTS5 색인)에서 근거 쪽을 찾아 읽고,
답에 `[[문서:쪽]]`을 달면 화면에서 해당 쪽 링크로 바뀝니다. IP당 하루 30문항, 인스턴스당 하루 800문항 제한(인스턴스 최대 3개).

```bash
python scripts/build_index.py                      # functions/index.db, functions/docs.json
cd functions && py -3.13 -m venv venv && venv/Scripts/pip install -r requirements.txt && cd ..
firebase functions:secrets:set ANTHROPIC_API_KEY   # 조직 API 키 입력 (Blaze 요금제 필요)
firebase deploy --only functions
```
