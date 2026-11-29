# Smart Shelf & Stock-Gap Inspector

Review potential shelf gaps from one authorized shelf photo or compare two photos of the same shelf. Examine the original perspective and the rectified shelf, review each facing, and download a derived JSON report. A shelf photo can support a visual review and cannot establish inventory quantities.

![Shelf Inspector in Edge with a before-and-after shelf and the saved A1 glare correction](docs/evidence/glare-review.png)

## Run locally

Verified on Windows 11 x64 with Python 3.13.15, Node 22.13.1 and Microsoft Edge. Run in PowerShell from this repository.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend/requirements.lock.txt
npm.cmd ci
npm.cmd run build
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8030 --no-proxy-headers --limit-concurrency 32 --no-access-log
```

Open [Shelf Inspector](http://127.0.0.1:8030/) in Edge. Stop the service with Ctrl+C. In a second terminal, confirm the process identity.

```powershell
Invoke-RestMethod http://127.0.0.1:8030/health/live
```

## Reproduce the glare correction

1. Keep **Synthetic glare comparison** and **Brightness baseline** selected. Choose **Run inspection**. The before image has glare on A1 and a visible gap at A2.
2. In **Findings**, activate **Review A1**, choose **Correct label**, set **Appears occupied** and use **Glare obscures detail** as the reason. Save the review.
3. Reload the page. A1 still shows the model’s original potential gap and the saved reviewer label. **Before and after** uses the reviewed A1 label. **Export findings** downloads the annotation history and comparison as JSON.
4. Select **Appearance classifier** and run the same sample to compare scores. Use **Saved inspections** to return to the reviewed run. The **Synthetic occlusion case** shows a missed gap at A2. The same review workflow records that correction.

To review a possible misplaced category, choose **Synthetic two-row shelf · upper row** and inspect A3. Its planogram expects drinks and the package reads RICE. In **Review A3**, accept the occupied finding, set **Observed category** to **Pantry** and save. The mismatch appears in the findings and in the derived JSON totals. The upper and lower sample options use separate regions of the same shelf image.

For owned photos, select **Authorized shelf photos**, select a before image and an optional after image, then mark the four corners of the same shelf row on each photo or enter the pixel coordinates. The single demo planogram divides the rectified row into three expected facings. Use corresponding views and ordered timestamps when supplying times.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd run test:browser
$env:SHELF_CPU_LABEL = 'AMD Ryzen 7 7840HS' # Set to your CPU model for a new report
.\.venv\Scripts\python.exe -m tools.evaluate
```

Build the web bundle before the Edge checks. The browser tests start an isolated service on loopback port 8130 with a temporary SQLite database. To regenerate the synthetic PNGs and fit the classifier from the recorded training split, run `python -m tools.fixtures` and then `python -m tools.train` with the repository virtual environment. Run `python -m tools.challenge` to regenerate and evaluate the separate two-row challenge.

[Architecture, evaluation, model card and owner learning exercises](docs/architecture.md) · [Per-facing results](data/evaluation-v1.json) · [Reviewed occlusion at 320 px](docs/evidence/occlusion-narrow.png)

## Data and scope

Processing stays on this computer. The server holds originals in memory during analysis and removes inbound metadata and pixels outside the marked shelf from stored previews. Details visible inside the selected shelf remain visible. Use **Delete inspection** to remove the local record and its previews immediately. The service expires previews after 24 hours and results after 30 days. Keep derived downloads under your own retention controls.

The demo uses original procedural shelf scenes and locally fitted coefficients. The detectors score gap versus occupied in the three-facing row. Category mismatches come from the reviewer’s observations and the expected planogram categories. Read the model card for glare, occlusion, packaging and generalization limits. Project licensing and publication remain owner decisions.
