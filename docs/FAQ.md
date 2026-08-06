# FAQ

**Does this send LinkedIn DMs?**
No. LinkedIn's User Agreement prohibits automated messaging and their detection is
good. LinkedIn is used for research only, the same public pages Google indexes. The
outreach happens by email, where business to business contact is normal and legal.

**Is cold emailing businesses legal?**
In Australia, yes, with conditions. The Spam Act 2003 permits it without prior consent
where the address was conspicuously published for business contact, the message is
relevant to that person's role, you identify yourself, and there is a working
unsubscribe. All four are enforced in `guard.py`. Check your own jurisdiction: the US
has CAN-SPAM, the EU and UK have GDPR and PECR which are stricter.

**Why will it not guess first.last@company.com?**
Because a guessed address was never published, so it has no consent basis. It is also
how you end up emailing people who never put their address anywhere, which is the
definition of spam. Guessing is rejected by design and it is not configurable.

**It skipped a company. Why?**
No published address was findable. That is the system working. Skip it and move on.

**Why only 40 a day?**
Deliverability. Forty a day from your own domain with a real reply address looks like a
person doing business development. Five hundred a day from a fresh domain lands you in
spam folders by Thursday, regardless of what the law says.

**Why does it search for the person's name plus company plus email?**
Because that usually surfaces something. The catch is that the top results are almost
always data brokers selling scraped contact databases. Those are filtered out (24 known
broker domains) because a broker address was never published by the person. Only
addresses on the company's own domain or a genuine public listing get through.

**Can I remove the human approval step?**
You can. You should not. It is the only thing between this and a spam cannon, and it is
the reason the emails are good enough to get replies.

**What do I do if someone asks to be removed?**
`python3 -m outreach.cli unsub their@email.com`. It is permanent and checked again at
send time, so even a draft already written will be blocked.
