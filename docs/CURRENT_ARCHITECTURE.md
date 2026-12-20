# Current Architecture

app/main.py serves static/index.html and JSON on one origin. app/db.py seeds SQLite from local data or public fixtures. RapidFuzz, TF-IDF and LSA resolve guide intents. Estimator and ranker enforce pricing scope. Browser memory holds the consented plan. Only language persists.
