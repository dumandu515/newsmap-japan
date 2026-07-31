NewsMap Japan Ver.3 導入手順
================================

【追加機能】
・Google Newsを一定間隔で自動取得
・ブラウザは60秒ごとに新着ニュースを確認
・新着記事を地図と一覧へ自動反映
・ニュース概要は2行で省略し「概要をもっと見る」で展開
・ニュース一覧は最初の20件だけ表示し「さらに20件見る」で追加表示
・ピンを押しても一覧へ勝手にスクロールしない

【上書きするファイル】
app.py
templates/index.html
static/js/app.js
static/css/style.css

【追加されるファイル】
realtime_state.py
run_realtime.py
start_newsmap_ver3.bat

【起動方法】
1. 現在動いているFlaskを Ctrl + C で停止する
2. このZIPの中身をNewsMap_ver2へ上書きする
3. 次のコマンドを実行する

   python run_realtime.py

または、start_newsmap_ver3.batをダブルクリックする。
ブラウザは http://127.0.0.1:5000 を開く。
反映されない場合は Ctrl + F5 を押す。

【更新間隔】
標準は15分ごと。ブラウザ表示は60秒ごとに確認する。
更新間隔を変更するときはWindowsのコマンドプロンプトで例として次を実行する。

   set NEWS_UPDATE_INTERVAL_MINUTES=30
   python run_realtime.py

最低間隔は5分。Google Newsへの負荷とPC処理時間を考えると15〜30分を推奨。

【重要】
通常の「python app.py」でも画面は動くが、ニュース自動取得はOFFになる。
リアルタイム運用時は「python run_realtime.py」を使う。
