# 工作週報產生器

每週日 09:00（台北）由排程讀取 LINE 每日清單網站的歷史快照，產生「將鼎工作週報」頁面。

    python3 weekly-report/build.py <清單網址> out.html [--note 週次=本週一句話]

清單網址含私人代碼，不放在程式庫裡。
