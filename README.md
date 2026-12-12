# 實驗課跑考對戰

看實驗課拍的照片、打出答案的雙人對戰練習遊戲。可以和機器人練習，也可以開房間跟同學即時對戰，不用登入。

## 規則

- 每人 10 顆心，每題 20 秒，兩個人各答各的，答完馬上結算、接著答下一題。
- 完全答對：對手扣 1 顆心。拼字差一點（錯 1–2 個字母、屬名對種名錯，或中文差一個字）：對手扣半顆。
- 答錯或時間到：自己扣半顆。
- 兩個人在 2 秒內都打中對方：互相抵銷。
- 機器人有簡單、普通、困難、魔王四個難度（答題速度和答對率不同，設定在 index.html 的 `BOT`），會多出你常錯的題目。答題紀錄存在這台裝置的瀏覽器裡。
- 累積 5、10、15、20 場會解鎖新角色。

## 線上對戰怎麼玩

1. 把網址傳給同學。
2. 一個人按「開房間」，把 6 位數房號念給對方聽。
3. 另一個人輸入房號按「加入」，房主按「開始對戰」。

連線是點對點（[PeerJS](https://peerjs.com/)，用它的免費配對伺服器）。少數學校或公司的網路會擋點對點連線，這時候只能和機器人練習。

## 檔案在哪

```
index.html                 遊戲本體（單一檔案）
img/char/                  5 個角色圖
vendor/peerjs.min.js       點對點連線元件（MIT 授權）
subjects/index.json        科目清單
subjects/<科目代號>/
  meta.json                科目名稱、作答提示、分類
  species.json             每個答案：ans 正確答案、acc 也算對的寫法、zh 中文名、cat 分類、id 辨認重點
  cards.json               每一題：哪張照片、答案是哪個、時期
  img/                     題目照片（已塗黑照片上印的答案）
  source/                  重建這個科目用的設定檔（見下面）
tools/build_subject.py     把照片資料夾變成一個科目
```

## 加一個新科目

1. 把照片照這個樣子放好，第二層資料夾的名字就是答案：

   ```
   <照片資料夾>/<分類>/<答案>/[<時期或細項>/]照片.heic|jpg|png
   ```

   例如 `組織學/上皮組織/Simple squamous epithelium/IMG_0001.jpg`。

2. 安裝工具（第一次才需要）：

   ```
   pip install pillow pillow-heif opencv-python-headless
   ```

   另外要裝 [tesseract](https://github.com/tesseract-ocr/tesseract)，包含 `chi_tra` 語言包，用來找出照片上印的答案並塗黑。

3. 在 repo 根目錄執行：

   ```
   python tools/build_subject.py --src "<照片資料夾>" --id histology --name "組織學實驗" --prompt "打出構造名稱，Enter 送出" --unit 個構造
   ```

4. 逐張檢查 `build/<科目代號>/review/` 裡的圖：太糊、空白、答案沒遮乾淨的，照下面的設定檔處理後重跑。
5. 把 `subjects/` 的變動 commit、push，GitHub Pages 幾分鐘後就會更新。

### `subjects/<科目代號>/source/` 設定檔（都可以不放）

| 檔案 | 用途 |
|---|---|
| `answers.csv` | `folder,stage,ans,acc,zh,notes`：改寫某個答案資料夾的正確答案、也算對的寫法（`;` 分隔）、中文名、辨認重點。`stage` 有填時只套用在那個時期。`ans` 寫 `-` 代表整個資料夾不出題。 |
| `cats.csv` | `folder,key,label`：第一層分類資料夾 → 分類代號與畫面上的名稱。 |
| `exclude.txt` | 一行一個照片的相對路徑，不放進題庫。 |
| `masks.json` | `{"相對路徑": [[x0,y0,x1,y1]]}`：自動塗黑漏掉的地方，用 0–1 的比例座標補塗。 |

`--src` 可以給好幾個照片資料夾。超過一個時，`exclude.txt` 和 `masks.json` 裡的路徑要用資料夾名稱開頭（例如 `顯微鏡照片/Cestoda/...`）。

寄生蟲科目的設定檔可以當範例。它的照片來自兩個資料夾：自己拍的顯微鏡照片，以及題庫練習「寄蟲實驗」去重後留下的 63 張圖（去重紀錄在 `source/quizbank_merge.csv`）。指令是：

```
python tools/build_subject.py --src "D:/題庫練習/寄生蟲相簿/顯微鏡照片" --src "D:/題庫練習/寄生蟲相簿/題庫寄蟲實驗" --id parasite --name 寄生蟲學實驗 --unit 種蟲 --note "圖卡上印的學名已經遮掉。" --green
```

## 開 GitHub Pages

repo 的 Settings → Pages → Build and deployment：Source 選「Deploy from a branch」，Branch 選 `main`、資料夾選 `/ (root)`，按 Save。幾分鐘後網址會出現在同一頁。
