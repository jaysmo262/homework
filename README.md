# Homework

A page that lists Brightspace assignments due today, tomorrow and later this week, each with its class, due time, a short summary and a link.

`homework.py` reads the Brightspace calendar feed (Calendar → Subscribe) and builds the page from `template.html`. It uses only the Python standard library.

- **On GitHub:** the workflow in `.github/workflows/build.yml` rebuilds the page every 2 hours and publishes it with GitHub Pages. The feed link is kept in the repository secret `HOMEWORK_FEED`, never in the code. To rebuild now, open the Actions tab and choose **Build homework page → Run workflow**.
- **On a computer:** put `{"feed": "<your feed link>"}` in `settings.json` (it isn't committed), then run `python homework.py`, or double-click `Open homework.bat` on Windows.
