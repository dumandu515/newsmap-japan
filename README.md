# NewsMap Japan Ver.2

## 襍ｷ蜍墓焔鬆�

```bash
pip install -r requirements.txt
python init_db.py
python update_news.py
python backfill_locations.py
python app.py
```

繝悶Λ繧ｦ繧ｶ縺ｧ `http://127.0.0.1:5000` 繧帝幕縺上�

Windows縺ｧ縺ｯ `start_newsmap.bat` 繧偵ム繝悶Ν繧ｯ繝ｪ繝�繧ｯ縺励※襍ｷ蜍輔☆繧九％縺ｨ繧ゅ〒縺阪ｋ縲�

## 荳ｻ縺ｪ讖溯�ｽ

- Leaflet縺ｫ繧医ｋ蜈ｨ蝗ｽ繝九Η繝ｼ繧ｹ蝨ｰ蝗ｳ
- MarkerCluster縺ｫ繧医ｋ繝槭�ｼ繧ｫ繝ｼ髮�邏�
- 繧ｭ繝ｼ繝ｯ繝ｼ繝峨�驛ｽ驕灘ｺ懃恁縲√き繝�繧ｴ繝ｪ讀懃ｴ｢
- 繝九Η繝ｼ繧ｹ荳隕ｧ縺ｨ繝槭�ｼ繧ｫ繝ｼ縺ｮ騾｣蜍�
- 繧ｹ繝槭�ｼ繝医ヵ繧ｩ繝ｳ蟇ｾ蠢�
- API: `/api/news`, `/api/stats`, `/api/filters`, `/api/health`
