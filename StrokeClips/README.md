# StrokeClips ｜ 逐球剪輯
雙擊 run.cmd，按 1 選底線後方全場轉播，按 2 選單人全身，再選影片。也可以從此目錄執行 `.\run.cmd "D:\video.mp4" --mode court` 或改成 solo。建議固定鏡位、固定幀率 30 fps。全場模式假設近遠場位於畫面上下半部。單人模式只改變姿態搜尋區，E2E-Spot 仍使用轉播模型，側拍可能漏判。

每次建立 runs 下獨立目錄，保存輸入副本、source.spot.json 與逐球結果。未檢出時只有副本和事件紀錄。依賴上層 .venv 套件、E2E-Spot、CTR-GCN 和本機 tennis_PY311，請保留相對位置。

- 每球擷取候選點前約 0.85 秒至後約 0.65 秒，片頭尾截斷。raw 是無標註重編碼影片，pose 加上骨架和階段，兩者均無聲。
- points.csv 每幀 33 個 MediaPipe 點，原片左上原點像素座標，visibility 是可見度，nan 表示未取得。npy 為相同資料，依影格、點、x/y/visibility 排列。圖上只畫可見度至少 0.4 的主要關節或連線。
- shots.json 含原片從 0 起算的閉區間、模型分數及 short_context。preview.jpg 顯示前十球。sample 是 rally.mp4 測試結果。
- E2E-Spot 取分數至少 0.5 的揮拍或發球峰值。CTR-GCN 使用 Fine-Tennis10 權重與 13 點重採樣，缺失過多時不分類。分數未校準。
- 啟動從剪輯起點算起，拉拍和出拍依手腕相對髖部速度低點估算，資料不足用時間比例。擊球取事件峰值單幀，後面均標收拍。未追蹤球拍接觸或估計真實啟動及收拍終點，缺少的階段可能為 null。請逐球核對。
- verify.py 接受結果目錄，核對兩種影片可解碼幀數、幀率、CSV 和 JSON，無法驗證辨識準確率。

## 逐球標註介面
雙擊 Review.cmd。啟動後會顯示 sample 範例。按「選影片並辨識」產生新結果，或用「開啟結果」選擇有 shots.json 的完整目錄。請保留該目錄的 raw 影片、npy 和 points.csv。

1. 左側點球次，上下鍵換球，空白鍵播放或暫停，左右鍵逐幀。點擊或拖曳彩色時間軸定位。倍速是目標速度，實際速度取決於解碼與繪圖效能。
2. 勾選放大，點右側關節列，紫圈標出該點。橘點及骨架只顯示可見度至少 0.4 的點，表格以原片左上角為原點。可見度低的關節仍可點選，缺測用橫線顯示。
3. 點階段名稱跳到起點。停在目標幀按「設為起點」或數字 1 至 5。上一段自動結束於前一幀。移動單幀擊球時同步移動收拍，也可再調收拍起點延長擊球段。啟動前留白，收拍延續至片尾。超出短片的動作需重新剪輯。
4. 每次修改直接寫入該資料夾的 manual.json。Ctrl+Z 復原本次開啟以來此球的修改，Ctrl+S 或「儲存此球」標記已確認。「還原模型」回到原始區間。請避免同時開兩個視窗編輯同一份結果。
5. 「匯出 CSV」更新同一資料夾 reviewed.csv，包含全部球次、確認狀態和五階段區間。原片幀從 0 開始，末幀含在區間內。介面顯示即時修正，原始 shots.json、points.csv、pose.mp4 不會改寫。

## 從 GitHub 取得程式後
此目錄提供桌面標註介面與辨識流程。媒體、模型權重、訓練資料與個人標註不隨程式發佈。Windows 啟動檔沿用開發機的 Conda 環境名稱及上層 .venv 路徑。若使用其他環境，請先啟用該環境，再於本目錄執行下列命令。

- **只檢查既有結果**　使用含 Tk 的 Python 3.11、NumPy、OpenCV 和 Pillow，執行 `python review.py`，按「開啟結果」。沒有 sample 時會顯示空白工作台。結果目錄需包含 shots.json 與各球的 001_raw.mp4、001.npy、001_points.csv 等對應檔案。
- **從新影片辨識**　需另備本機專案的 E2E-Spot/tennis.py、[spot](https://github.com/jhong93/spot) 程式與 tennis_rny002gsm_gru_rgb 權重，以及 [CTR-GCN](https://github.com/Uason-Chen/CTR-GCN) 程式與本專案訓練的 fine10.pt。E2E-Spot 和 CTR-GCN 均放在 StrokeClips 同層。開發版 CTR-GCN 的 Model 支援 base_channel=16，spot 的 GSM 使用 torch.zeros_like 以支援 CPU。原版倉庫未包含這些本機修改。開發環境使用 PyTorch 2.2.2、torchvision 0.17.2、timm 0.5.4、MediaPipe 0.10.21、NumPy 1.26.4。
- **測試**　test_review.py 使用 sample 中五球範例的副本；test_pipeline.py 使用 sample/source.mp4 重新辨識。這兩項測試需要本機範例。另可用 `python verify.py "結果目錄"` 檢查自己的輸出。
