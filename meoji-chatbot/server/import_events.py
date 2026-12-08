"""Import an actual event export into the standalone catalog. No built-in fixtures."""
import argparse
import json
from meoji_chat.catalog import normalize
from meoji_chat.standalone import create_app

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('file', help='Actual event JSON array with provenance')
    args = parser.parse_args()
    with open(args.file, encoding='utf-8-sig') as f:
        rows = json.load(f)
    if not isinstance(rows, list) or len(rows) > 10000:
        raise SystemExit('최대 10000개 행사 배열이 필요합니다.')
    events = [normalize(row) for row in rows]
    if len({e['id'] for e in events}) != len(events):
        raise SystemExit('중복 행사 id가 있습니다.')
    app = create_app()
    with app.extensions['chat_store'].connect() as db:
        db.executemany('INSERT INTO catalog VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',
                       [(e['id'], json.dumps(e,ensure_ascii=False)) for e in events])
    print(f'{len(events)} events upserted. No existing events were deleted.')
