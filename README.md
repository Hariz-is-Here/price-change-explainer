# Price change explainer

Tells procurement at Randicor Epic Sdn Bhd why a product's price changed since last year: which items went up or down, how much each one adds, and the reason each supplier gave, with every reason traced back to its file, sheet and row.

- Author: Muhammad Hariz Bin Zulkarnain

## Which scenario fits you?

This is **Scenario 1**: the company does not change how it works. Suppliers keep emailing prices and the item manager keeps the Excel price lists, and this tool finds the reasons behind a price change.
If your company is **ready to adopt a new supplier price submission system**, go to [Price change explainer extended](https://github.com/Hariz-is-Here/price-change-explainer-extended) (Scenario 2).

## Status

Work in progress (capstone build, December 2026). The cleaning, the comparison, the AI answer, the app pages and the Windows installer work. The evaluation comes next, and the rest of this README gets filled in then.

## Install and use

1. Download `PriceChangeExplainer-Setup-<version>.exe` from the [Releases page](https://github.com/Hariz-is-Here/price-change-explainer/releases).
2. Run it. The installer isn't signed, so Windows may say it protected your PC. Click **More info**, then **Run anyway**. It installs just for you and needs no admin rights.
3. Open **Price Change Explainer** from the Start menu. A black window opens with the app, and your browser opens on it. Closing that window stops the app.
4. The first time, paste your OpenAI API key and press **Test key**, then choose the two folders or press **Use sample data**, and press **Save and start**.
5. Choose a product and read why its price changed. **Print** or **Download Excel** to pass the answer on. The **Files** page shows how your files were read and cleaned.

The key is yours, and your OpenAI account pays for each answer (about 0.005 USD per product). Your settings, saved answers and run log stay in `%APPDATA%\PriceChangeExplainer`. To uninstall, use Windows Settings, Apps. It asks whether to remove that folder too, and the default is No.

## Try it with the sample

No legacy system? Press **Use sample data** in the first-run pop-up. The sample has three products: 200001 (rice cooker 1.8L), 200002 (rice cooker 1.0L) and 200004 (air fryer 4L), with only the items, suppliers and files they use.

A good first question: open 200001 and ask why its price went up.

## License

MIT. See [LICENSE](LICENSE).
