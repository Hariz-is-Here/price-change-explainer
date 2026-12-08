# Price change explainer

Tells procurement at Randicor Epic Sdn Bhd why a product's price changed since last year: which items went up or down, how much each one adds, and the reason each supplier gave, with every reason traced back to its file, sheet and row.

- Author: Muhammad Hariz Bin Zulkarnain

## Which scenario fits you?

This is **Scenario 1**: the company does not change how it works. Suppliers keep emailing prices and the item manager keeps the Excel price lists, and this tool finds the reasons behind a price change.
If your company is **ready to adopt a new supplier price submission system**, go to [Price change explainer extended](https://github.com/Hariz-is-Here/price-change-explainer-extended) (Scenario 2).

## Status

Work in progress (capstone build, December 2026). The cleaning, the comparison, the AI answer, the app pages and the Windows installer work. The evaluation on four unseen products is done: see [submission/evaluation.md](submission/evaluation.md) and [submission/cost_estimate.md](submission/cost_estimate.md). The rest of this README gets filled in next.

## Install and use

1. Download `PriceChangeExplainer-Setup-<version>.exe` from the [Releases page](https://github.com/Hariz-is-Here/price-change-explainer/releases).
2. Run it. The installer isn't signed, so Windows may say it protected your PC. Click **More info**, then **Run anyway**. It installs just for you and needs no admin rights.
3. Open **Price Change Explainer** from the Start menu. A black window opens with the app, and your browser opens on it. Closing that window stops the app.
4. The app opens on the **Start** page. Paste your OpenAI API key and press **Test key** (the model is already set to gpt-6-luna). Then choose the two folders or press **Use sample data**, and press **Save and start**. The app reads and cleans the files and shows what it found.
5. Press **Open the products**, choose a product and read why its price changed. **Print** or **Download Excel** to pass the answer on. The **Files** page shows how your files were read and cleaned.

Next time the Start page remembers your choices and tests the saved key by itself, so it's one button to read the files again.

The key is yours, and your OpenAI account pays for each answer (about 0.005 USD per product). Your settings, saved answers and run log stay in `%APPDATA%\PriceChangeExplainer`. To uninstall, use Windows Settings, Apps. It asks whether to remove that folder too, and the default is No.

## Where your files come from

The app runs on your own computer and reads your files where they already are. You point it at two folders on the Start page. **Choose folder** opens the normal Windows folder window. After that it only looks in those two folders. It doesn't search the rest of your PC, and it never copies, uploads or changes a file.

- **Export folder.** The six files the legacy system saves from its EXPORT screen: `SAP_EXPORT_BOM.csv`, `SAP_EXPORT_COSTED_BOM.csv`, `SAP_EXPORT_PRICE_CONDITIONS.csv`, `SE16_LFA1.txt`, `SE16_MARA.txt` and `SE16_TCURR.txt`. They have to be in that folder itself, not in a subfolder.
- **Company files folder.** Last year's product BOMs (`OldBOM_FY2025_<product>.xlsx`) and the item manager's supplier price lists (`PriceList_<item>.xlsx`). Subfolders are fine. Anything else in there is skipped, and the Files page lists it.

When something changes, say a new export from the legacy system or an updated price list, press the button on the Start page again, or **Read and clean the files again** on the Files page. There's nothing to drag in or upload.

Only `.csv`, `.txt` and `.xlsx` files up to 20 MB are read. Workbooks with macros are refused and formulas are never run. Your files stay on your computer. When you ask for an AI answer, only the facts for that one product (its numbers and the supplier remarks behind them) go to OpenAI.

## Try it with the sample

No legacy system? Press **Use sample data** on the Start page. The sample has three products: 200001 (rice cooker 1.8L), 200002 (rice cooker 1.0L) and 200004 (air fryer 4L), with only the items, suppliers and files they use.

A good first question: open 200001 and ask why its price went up.

## Demo video

About two minutes, with captions and no sound. It goes through the Start page, reading and cleaning the files, then asks why 200012 (slow cooker 3.5L) got more expensive. The answer shows each supplier's reason with its file, sheet and row, and the items with no reason recorded.

https://github.com/user-attachments/assets/9120647e-ebd3-491a-a612-d8a8a9e4422d

## License

MIT. See [LICENSE](LICENSE).
