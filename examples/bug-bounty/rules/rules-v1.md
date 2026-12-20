DEMO DATA: invented rules of an invented bug bounty program, made to show rule versions sealed on chain.

# DEMO-BOUNTY: security rules for the example-wallet library, version 1

Scope: the example-wallet library, release 1.x, and its key-handling code.
Out of scope: third-party servers, social engineering, denial of service.

Rewards (paid by the maintainer, fictional):
- critical (key or fund loss): 2 000 USD
- high: 800 USD
- medium: 200 USD

Duplicates: the first valid report of an issue gets the reward. "First" is the report whose
salted seal (`mor seal report.md --salt`) is mined in the lowest block. Reports are handed in
privately, as the file plus its seal receipt; nothing about the issue goes on chain.

This version is sealed with `mor seal rules-v1.md`; a later version names this seal's transaction.
