# Contributing

Issues and pull requests are welcome.

- Never attach your own `heatmap.html`, exports or `.env` to an issue: they contain your GPS tracks or keys.
  Use the demo (`python heatmap.py demo`) to show a problem.
- Run the tests before a pull request: `python -m unittest discover -s tests`
- Keep it dependency-free (Python standard library), except `fitdecode` for FIT files.
