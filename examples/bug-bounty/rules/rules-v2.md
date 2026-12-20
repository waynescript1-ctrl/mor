DEMO DATA: invented rules of an invented bug bounty program, made to show rule versions sealed on chain.

# DEMO-BOUNTY: security rules for the example-wallet library, version 2

Scope: the example-wallet library, releases 1.x and 2.x, and its key-handling code.
Out of scope: third-party servers, social engineering, denial of service.

Rewards (paid by the maintainer, fictional):
- critical (key or fund loss): 3 000 USD
- high: 800 USD
- medium: 200 USD

Duplicates: the first valid report of an issue gets the reward. "First" is the report whose
salted seal (`mor seal report.md --salt`) is mined in the lowest block. A later duplicate gets
10 % of the reward if it adds a working proof of concept the first report did not have.
Two reports sealed in the same block share the reward.

A report is judged by the version of these rules in force at the block its seal is mined in
(`mor rules-at --block N`). This version replaces version 1: it is sealed with
`mor seal rules-v2.md --replaces <txid of version 1>`.
