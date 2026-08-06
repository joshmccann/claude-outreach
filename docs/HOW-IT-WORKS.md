# How it works

```
  ICP  ->  find      public LinkedIn + company pages, via search
        ->  enrich    the business's own contact/team/footer page
        ->  guard     is this address published, relevant, not suppressed, in budget
        ->  draft     Claude writes one email, 90 words, specific or it refuses
        ->  review    you read every one
        ->  send      only with --approve, guard runs again at send time
```

Guard runs **twice**, once before drafting and once at send. A person who opts out
between those two moments is still protected.

## The personalisation test

`compose.py` instructs the model to return `INSUFFICIENT` rather than write filler when
the research is thin. If the draft would still make sense with the company name swapped
out, it is not personalisation, it is a mail merge. Mail merge is what gets domains
blocklisted, so the tool would rather send nothing.

## Deliverability

40 a day, one per company, from your own domain, with a real reply address and List
Unsubscribe headers. That profile looks like a person doing business development,
because it is. Blast 500 a day from a fresh domain and you will be in spam by Thursday
regardless of what the law says.
