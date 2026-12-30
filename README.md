# My Path
This repository contains source only; no Windows executable is included.

## Campaign Study Planner additions

The Campaign Roadmap manages multiple PDF tracks, queues or pauses campaigns, and distributes chapter study, practice, and portfolio boss missions across selected study days. Review the proposed schedule before applying it. Completed campaign missions and their proof stay in the database when you adjust future dates.

Practice missions require a proof note or path to earn XP. The Daily Checklist includes due recall questions, a focus timer, and local AI proof review. Ollama remains optional; when it is offline, proof review and regular scheduling continue with local fallback text. The first-run wizard stores the preferred study days, time budget, and pace in local settings.

Settings also includes accessibility controls, optional reminders, Quick Capture, track template JSON import/export, portfolio and weekly reports, and ZIP backup/restore. All data remains in the local SQLite database; Ollama requests are limited to the configured local endpoint.

On Windows, build_exe.bat can build an executable from source using uv. A separate Windows build was smoke-tested on one machine, not on other PCs.

A local desktop app with a native pywebview window. It serves its plain HTML, CSS, and JavaScript UI from a temporary port bound to 127.0.0.1. The Python backend uses the existing SQLite database and applies safe migrations as needed.

## Start

On Windows, double-click run.bat to launch the native desktop app from source.

Progress is saved to SQLite after each change. The EXE stores its database and JSON backups under %LOCALAPPDATA%\GrowthSystem, so progress stays available after closing or updating the app. The source launcher keeps the database beside the Python files. The first source launch may install pywebview and pypdf into a local .venv.

Run python launch.py --browser to explicitly use the system browser. Run build_exe.bat to rebuild the standalone executable. Run run-desktop.bat to use the earlier Tkinter interface. On macOS or Linux, install the requirements and run sh run.sh.

The project has no Node or frontend build step. Install Python 3.10 or newer, then use python -m pip install -r requirements.txt if you want to install dependencies yourself. Use python -m unittest -v from this folder to run the test suite.

## Existing features

The app keeps its SQLite data, guardrails, priorities, calendar, study planner, daily checklist, portfolio, deep work and risk logs, stopping list, blueprint, and 90-day snapshots. Exports use native save dialogs and retain JSON and Markdown formats. A source run stores growth_system.db and its automatic JSON backup beside the Python files. The packaged Windows app stores its persistent database under %LOCALAPPDATA%\GrowthSystem and creates a fresh database on first launch; personal study data is not bundled into the distributable.

The dark interface uses neutral grey surfaces, blue accents, and red alerts. Navigation stays inside the app window.

## Study Planner

Create and manage tracks and chapters as before. Choose Import PDF TOC to open a native file picker. The importer reads bookmarks first, then looks for chapter headings in the first 100 pages. Review entries, uncheck unwanted chapters, edit titles, and import them into a new track. If parsing finds no chapters, paste Title | Page lines instead.

Each imported chapter gets a start page, cached page text in SQLite, today’s scheduled date, a read task, and a neutral local practice template. Chapter completion still requires completed practice and a proof note or path. Study plans can be reviewed, edited, and saved before applying them.

Use **Suggest Practice** for an editable draft; if Ollama is unavailable, a useful local template is still produced. **What To Do** generates a structured action plan when Ollama is connected. **Ask the Book** searches locally extracted text and uses Ollama for a cited answer when available; otherwise it displays matching page excerpts. Answers can be copied, saved as a calendar task, or turned into a recall card. The PDF preview lets you skip entries, edit titles, and merge adjacent or split sections while retaining page ranges and extracted text.

Tracks and chapters can store a study domain, local lab name, authorization reminder, and remediation focus. Security and networking imports use a neutral defensive Markdown practice template. Each chapter also has a **Practical Lab Guide** for Burp-based learning. Its example commands install Docker and start or stop a Juice Shop container bound to `127.0.0.1:3000`; it guides you to inspect only that local training app and save observations as proof. The first image download needs internet, but the running lab is local. Do not point Burp or the guide at public systems. Ollama Settings exposes separate local Muse (primary) and Qwen (fallback) URL and model slots; both are validated as loopback URLs. Settings also lets you choose any week start day, which affects the calendar, dashboard streaks, and weekly reports.

### Connect local Ollama (optional)

1. Install Ollama for Windows from [ollama.com/download/windows](https://ollama.com/download/windows).
2. Open PowerShell and run `ollama pull llama3` to download the default model. Ollama documents `llama3` as a 4.7 GB model; choose a smaller model from its library if disk space is limited.
3. Start Ollama from its Windows app. If the app reports **Offline**, open PowerShell and run `ollama serve`.
4. In My Path → Study Planner → **Ollama settings**, keep the URL as `http://localhost:11434`, click **Detect models**, choose an installed model, and use **Test connection**. The app only accepts localhost URLs.

Without Ollama, PDF import, extracted-text storage, local keyword search, editable offline practice drafts, and all other app features remain available. Ollama requests only run in background threads.

## Files

- web/ contains the vanilla JavaScript desktop UI.
- web_app.py serves the UI and JSON API on loopback.
- study_store.py holds study schema migrations and guardrails.
- pdf_toc.py parses local PDF bookmarks and headings.
- local_ollama.py makes optional local model requests.
- launch.py starts the native app. Browser mode requires the explicit --browser flag.
- launch.pyw supports a console-free Windows start and logs startup failures to growth-launch.log.
- run-desktop.bat starts the original Tkinter app.
- requirements.txt lists pywebview and pypdf.

## Browser source launcher (Windows)

Double-click `Start-GrowthSystem-Browser.bat` to open this source copy in a browser. Keep its console window open while using the app; close the window when finished.

This launcher requires Python 3.10 or newer and does not install packages. PDF outline and heading import require pypdf.

## Contributing and verification

Create a branch for changes, run `python -m unittest` from the project folder, and describe the change and its tests in a pull request. Node.js on PATH is needed for the JavaScript renderer test; without it that test is skipped. Use synthetic data for testing and keep personal databases and backups out of commits.

On 2026-12-30, 56 automated tests passed with Node available. The Windows build was smoke-tested on one machine; not all features or other PCs were tested.

Ideas, bug reports and pull requests are welcome from anyone who wants to help improve My Path. No license has been selected yet.
