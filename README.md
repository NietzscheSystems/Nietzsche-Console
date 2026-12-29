# Nietzsche Console 2.21.0

Nietzsche Console is the private workspace from [Nietzsche Systems](https://nietzschesystems.github.io/Nietzsche-Systems/) for AI and coding work. Organize project decisions, compare saved runs, inspect authorized training telemetry and preview automations before running them.

## A review workflow

1. Record the task, code revision and expected result in a project. Keep test commands and observations in the lab book.
2. Run the code in your development environment. Save the results in ML Studio with the dataset, tokenizer and checkpoint references.
3. Compare like-for-like runs, review the failures and record a decision. Leave a task for any check that still needs evidence.

Use the dedicated Training Monitor for live results. Opening ML Studio leaves the monitor disconnected.

## Sign in

[Open Nietzsche Console on GitHub Pages](https://nietzschesystems.github.io/Nietzsche-Console/)

Enter your email address and select **Send sign-in code**. Type the six digits from your email into Nietzsche Console. The same email opens the same workspace on another device. A new account starts with an empty workspace. Use **Account → Sign out** when you finish on a shared device.

## Automations

[Open Automations](https://nietzschesystems.github.io/Nietzsche-Console/?v=2210#automations) and select a template or **New automation**. Choose a trigger and action, then review the live preview. Clear **Enable on save** to keep a rule paused. Existing reminders continue to work. Templates stay inactive until you save and enable them.

- Match task deadlines or completions, calendar dates or evaluated runs saved in ML Studio. The live Training Monitor feed stays separate. Filter by text or source project where available.
- Show a reminder on the dashboard, create a task, schedule an event or raise an open task’s priority. Task and event titles accept `{name}`, `{date}`, `{project}` and, for saved evaluations, `{epoch}`. Tasks are created immediately with the selected due date.
- Use daily, weekday or weekly schedules in the current device’s local time. Checks run at sign-in, on edits, when the tab becomes visible and about once a minute while it is visible. Keep the app open and signed in. A late start can run today’s schedule, but past days are skipped. There is no background service or external messaging.
- **Preview** shows matches without changing them. **Run now** applies pending actions once, even for a paused rule. **Check now** evaluates all active rules. **Run history** links to the resulting task or event. Reminders display current matches without adding history entries.

A rule acts once per matching record and occurrence, such as a due date, evaluated epoch or scheduled day. Renaming an item or reloading the app does not replay that action. Generated tasks and events can appear in reminders but cannot trigger further writes. More than 25 pending actions for a rule require review. Open **Preview** to apply a batch of 25 and pause for review, or narrow the rule. A sync conflict pauses automatic changes. Importing a JSON file pauses rules that can make changes until you explicitly enable them again.

## Connect your own trainer

[Training Monitor](https://nietzschesystems.github.io/Nietzsche-Console/#monitor) supports one private trainer per signed-in browser tab. **Nietzsche** switches to the existing owner-only feed. **Connect trainer** opens setup. The trainer must report metrics. The monitor cannot discover an unrelated running process or inspect its weights.

### Local Python

1. Download [nietzsche_monitor.py](https://nietzschesystems.github.io/Nietzsche-Console/nietzsche_monitor.py) next to your training script. It uses only Python’s standard library. To try a simulated run first, use `python3 nietzsche_monitor.py --demo`.
2. Start the helper before training, then call `log` from a single process. Supply your own loop variables. Report only the metrics you have. Pass a short checkpoint label after saving successfully.
3. In **Connect trainer**, paste the metrics URL and read key from your terminal and choose **Test & connect**. Keep the terminal private. If the browser prompts for local network access, allow it for this site to reach your own trainer. A browser that blocks loopback requests requires a reachable HTTPS feed instead.
4. Leave the Python process running until the last update appears. Use **Disconnect** to forget the connection in Console. Use `monitor.rotate_key()` in Python to invalidate a local key, or `monitor.close()` to stop the endpoint.

```python
from nietzsche_monitor import TrainingMonitor
monitor = TrainingMonitor("My model").start()

# Inside the training loop
monitor.log(epoch=epoch, step=step, loss=float(loss))

# After validation, only when measured
monitor.log(status="evaluating", epoch=epoch, val_loss=float(val_loss),
            accuracy=float(correct) / total)

# After training
monitor.finish()
```

### Google Colab

[Open the starter notebook](https://colab.research.google.com/github/NietzscheSystems/Nietzsche-Console/blob/main/Training_Monitor_Colab.ipynb). Run the first two cells. Select **Open Training Monitor** in the output and **Connect notebook** in the new Console tab. Keep the runtime and its output open. Run the example training cell, or use your own loop.

To use an existing notebook, upload the helper to the Colab runtime, import `TrainingMonitor` and use `monitor = TrainingMonitor("My model").start_colab()`. Start this in a separate cell before the training loop. Log the same scalar metrics as in the local example. A running job needs an existing telemetry hook or a safe opportunity to add one. **Stop sharing** ends the panel connection. Use `monitor.close()` to shut down the listener.

The panel reads the runtime through Colab’s private port proxy. The browser requests reports from that panel after you accept the connection. Allow the new tab to open and keep the output active. Some notebook or browser policies can prevent the panel from opening or communicating. Use an authenticated trainer URL if the notebook cannot reach Console.

### Another trainer or framework

Serve a JSON response over HTTPS at an address you control. Set CORS to allow `https://nietzschesystems.github.io`, GET, OPTIONS and the Authorization header. Console omits cookies, rejects redirects and sends a supplied read key as a Bearer token to the exact URL you enter. Use a dedicated read-only token. Never enter a workspace credential, provider key, or administrator key. Use no query string or fragment.

Send one report or an object containing `name`, a stable `run_id` and a chronological `history` array. The Python helper exposes this structure through `snapshot()`. Keep responses under 192 KiB. Use UTC timestamps and fractions for accuracy. Other optional numeric fields include `total_epochs`, `total_steps`, `val_loss`, `perplexity` and `learning_rate`.

```json
{"name":"Experiment A","epoch":3,"step":240,"loss":1.24,"accuracy":0.67,"checkpoint":"epoch-2","status":"training","updated_at":"2026-12-28T17:30:00Z"}
```

While visible the monitor checks every 10 seconds and charts up to 120 reports. Each metric uses its latest reported value. Reports over two minutes old are marked stale during active training. If no timestamp is supplied the report age is unknown. A checkpoint label does not verify a saved file. Custom connections, keys and recent metrics stay in the tab’s memory and are not saved to Console cloud storage, backups or ML Studio. Sign-out or page reload requires reconnecting.

## ML Studio

[Open the desktop](https://nietzschesystems.github.io/Nietzsche-Console/#studio) or select **Studio** after signing in. Start in Personal lab or use **+** to create a project. Its records belong to your account. Use the dock to switch tools. Drag a window by its title bar, resize from its lower corner or use **Arrange**. On a phone, each tool fills the desktop.

- **Runs** shows saved experiments for the selected project. Use the separate [Training Monitor](https://nietzschesystems.github.io/Nietzsche-Console/#monitor) tab for live progress and checkpoints. The Studio dock shortcut opens that tab.
- **Compare** lists saved runs from the current project. Changes appear for two distinct runs with matching, nonempty evaluation set and tokenizer IDs. Confirm the scoring method and test examples yourself. Accuracy changes are in percentage points.
- **Log run** records a planned, running, paused or evaluated experiment. Import a JSON evaluation and review the selected epoch before saving. The importer accepts a single object or a report containing rows or scores. Use fractions for accuracy, percentages for accuracy_percent, and JSON numbers for loss and perplexity. No prompts, raw reports or weights are uploaded by the importer. Checkpoint references and dataset IDs visible in the form are part of the saved record.
- **Datasets** records source paths, versions and split notes. **Lab book** keeps observations tied to a project.
- **Research** stays in the Studio dock and shows **Coming soon**. Opening it leaves your workspace and bookmarks unchanged.
- **Training Monitor → Nietzsche** renders the owner dashboard in the Nietzsche Console page. It reads projected metrics from the separate private Nietzsche Training Monitor Appwrite project using the existing verified Console owner session. Function requests and replies are encrypted end to end; no account keys, report data, connection frames or popups are embedded in public source. Live data checks are every five seconds while active, with slower checks when idle to conserve the free plan. The source heartbeat timestamp and saved report results are preserved independently.

If a cached monitor fails to open, reload [Nietzsche Console](https://nietzschesystems.github.io/Nietzsche-Console/?v=2210#monitor). Keep the browser’s site data so pending drafts remain available.

### Browsing controls

[Open the standalone browser](https://nietzschesystems.github.io/Nietzsche-Console/browser/) to browse sites or access existing bookmarks. Choose **+** to open a tab or use the star to bookmark the starting link. Reloading or closing the browser ends those tabs.

**Open once** allows a visit. **Always allow** remembers that exact scheme, hostname and port. Use **Sites → Forget** to ask again on the next visit. Approvals, bookmarks and search preferences stay in this browser profile and are shared by people using it. Avoid saving private links on a shared computer. Web search starts with Bing unless you have a saved preference. The start page also offers Wikipedia, Google and DuckDuckGo.

- Supported HTTPS pages load in separate sandboxed frames. The exact private training monitor origin can use its own origin for authenticated API calls, while all other websites use the existing more restrictive sandbox. A per-tab content policy restricts the page to the approved origin. Redirects or links to another site may be blocked. When only a destination origin is available, Nietzsche offers its home page. Paste an exact link into the address bar to request it directly. The site may still load resources from elsewhere.
- Other sites can disable embedding. GitHub and Hugging Face offer optional public repository or model searches here. Submitting one sends the query to the indicated catalog after site approval. The full sites, Colab, Kaggle and some search engines may require an external browser. Choose **Open externally** only if you want to leave Nietzsche.
- Some blocked pages look blank because browsers hide loading details. Use **Page not showing?** to see options. Sign-in, storage, pop-ups and downloads can be limited inside tabs. The address bar, history, reload, star and external link refer to the addresses opened through Nietzsche. Links followed inside another site's page can change its contents without reporting the new URL.

The experimental [Mac browser branch](https://github.com/NietzscheSystems/Nietzsche-Console/tree/browser-preview) adds top-level site checks inside its own WebKit tabs. A one-time approval covers that tab’s current visit. The checks do not filter subresources or replace network controls.

## How access works

Anyone can visit the sign-in page. Workspaces require an active Appwrite session with a verified email address. The app checks the account before loading data, when restoring a tab and periodically while open. If it cannot verify the session, it locks the workspace. An internet connection is required to open the app.

Appwrite stores one row per account. New browser drafts and the previous recovery snapshot are encrypted with Web Crypto. The draft key is retrieved from account preferences after authentication. This protects the browser copy after sign-out. The server stores the workspace JSON and the key, so this is not end-to-end encryption. Appwrite may remember an active session until you sign out.

## Moving existing work

Older workspaces keep their previous contacts, companies, deals, logs and transactions in cloud saves and **Settings → Export JSON**. Existing follow-ups are ordinary tasks. Rules for retired tools stay in backups and no longer run.

The app leaves older browser data untouched. Earlier local workspaces do not have verified owners and cannot be automatically assigned to whoever signs in first. If you have a JSON backup, open **Settings → Import JSON** after signing in. If you used the standalone 2.2 file, open that original copy in its original browser and select **Settings → Export JSON** first.

Import replaces the current workspace after confirmation. Export important work first. The previous snapshot can be restored in the same browser. JSON downloads contain readable data. Keep them private.

## Saving

The status button opens Settings. **Cloud synced** means Appwrite confirmed the latest read or write. **Saved here · pending** means the latest edits are in an encrypted browser draft. Reopen the same account in this browser to resume. **Sync paused** lets you retry after a connection problem. If the browser reports a save error, export the workspace before closing.

If the cloud data has changed since the last read, an alert gives you the option to export both copies and choose which to keep. Avoid editing from multiple devices at the same time. The version check and update are separate requests.

## Model research

We use the internal model to exercise monitoring, evaluation, checkpoint recovery and review workflows. The Model research tab describes this work. It makes no provider calls and does not change your workspace.

## Running and testing

No build step is needed. See [Appwrite setup](APPWRITE-SETUP.md) for hosting requirements. Run `node --test tests/*.test.cjs` on Node.js 24. These offline tests simulate Appwrite, browser storage and DOM controls. No credentials are required. With Python Playwright and its Chromium and WebKit browsers installed, run `python3 tests/web_tabs.py` for offline browser tests.

Run `python3 tests/automations_browser.py` for previews, reminders, scheduling, run history and backup imports. Run `python3 tests/console_browser.py` to verify navigation and data compatibility in a simulated signed-in workspace. Set `CHROMIUM_PATH` if using a local browser executable.

Run `python3 tests/studio_training.py` with Python Playwright to check that Studio uses saved project runs, manual import works and only the dedicated Training Monitor page opens a private connection. Set `CHROMIUM_PATH` for a local executable and `WEBKIT_PATH` to include WebKit. The test simulates the workspace and monitor.

File entries contain text or metadata. Reminders run inside the app.

Run `python3 tests/trainer_helper.py` to check the helper and example loop. Use `tests/trainer_browser.py` and `tests/notebook_browser.py` with Playwright and Chromium for the private connection flows. These use simulated accounts and a real local trainer. The notebook test simulates Colab’s port proxy.
