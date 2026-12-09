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
python scripts/build.py                  # public/
npx pagefind --site public --force-language en
firebase deploy --only hosting:2026alljh
```
