"""The game itself: everything that decides how a rated game is played, and nothing else.

benchmark.py fingerprints every file here, and a game counts for the ratings only if it was played on a final
fingerprint. So a change here, however small, needs either proof that recorded games replay the same
(`clocktower verify`) or new rated games.
"""
