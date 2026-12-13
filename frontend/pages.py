"""Page registry: template body, title, active nav item and extra
CSS/JS for each page. Generated from translated-tafsirs/ui, then edited.
"""

PAGES = {
    'about': {'title': 'About', 'nav': 'about', 'css': ['landing', 'info'], 'js': []},
    'ai-review': {'title': 'AI translation review', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'become-a-reviewer': {'title': 'Become a reviewer', 'nav': 'reviewer', 'css': ['reviewer'], 'js': ['reviewer']},
    'change': {'title': 'Change', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'contact': {'title': 'Contact the team', 'nav': 'none', 'css': ['info'], 'js': ['info']},
    'how-checking-works': {'title': 'How a passage is checked', 'nav': 'none', 'css': ['info'], 'js': []},
    'index': {'title': 'Read the scholars in your own language', 'nav': 'none', 'css': ['landing'], 'js': ['landing']},
    'my-notes': {'title': 'My notes', 'nav': 'notes', 'css': [], 'js': ['account']},
    'my-suggestions': {'title': 'My suggestions', 'nav': 'none', 'css': ['suggest'], 'js': ['sugglist']},
    'not-found': {'title': 'Page not found', 'nav': 'none', 'css': ['errors'], 'js': []},
    'raise-a-change': {'title': 'Raise a change', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'releases': {'title': 'Releases', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'review-queue': {'title': 'Review queue', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'reviewers': {'title': 'Reviewers', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'reviewers-only': {'title': 'Reviewers only', 'nav': 'none', 'css': ['reviewer'], 'js': []},
    'session-expired': {'title': 'Session expired', 'nav': 'none', 'css': ['errors'], 'js': []},
    'sign-in': {'title': 'Sign in', 'nav': 'none', 'css': ['account'], 'js': ['account']},
    'signed-out': {'title': 'Signed out', 'nav': 'none', 'css': ['errors'], 'js': []},
    'sources': {'title': 'Sources', 'nav': 'none', 'css': ['info'], 'js': []},
    'suggest-a-fix': {'title': 'Suggest a fix', 'nav': 'none', 'css': ['reader', 'suggest'], 'js': ['suggest']},
    'suggestion-approved': {'title': 'Your suggestion was approved', 'nav': 'none', 'css': ['errors'], 'js': []},
    'suggestion-sent': {'title': 'Suggestion sent', 'nav': 'none', 'css': ['suggest'], 'js': ['sugglist']},
    'surahs': {'title': 'Choose a surah', 'nav': 'read', 'css': [], 'js': ['library']},
    'surah': {'title': 'Surah', 'nav': 'read', 'css': [], 'js': ['library']},
    'read': {'title': 'Read', 'nav': 'read', 'css': ['reader'], 'js': ['recitation', 'reader', 'account']},
    'verify-passage': {'title': 'Check this passage', 'nav': 'review', 'css': ['reviewer', 'review'], 'js': ['review']},
    'who-sees-what': {'title': 'Who sees what', 'nav': 'none', 'css': ['info'], 'js': []},
}
