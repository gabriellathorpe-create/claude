import random

PHRASES = [
    "New logos don't chase themselves.",
    "Every no is closer to a yes.",
    "Pipelines are built on Tuesdays like this.",
    "The scoreboard doesn't lie — go get it.",
    "Champions make calls when it's hard. Be a champion.",
    "Your future pipeline is being built right now.",
    "The reps at the top of that board didn't get there by accident.",
    "Momentum is contagious — start it.",
    "Close fast, close often — let's go.",
    "One more meeting changes everything.",
    "Outwork the competition before lunch.",
    "Book it. Demo it. Win it.",
    "Numbers talk. Excuses walk.",
    "Stack the meetings, stack the wins.",
    "Be the rep that sets the pace today.",
]


def random_closer() -> str:
    return random.choice(PHRASES)
