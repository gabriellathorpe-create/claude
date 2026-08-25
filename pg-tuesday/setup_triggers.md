# PG Tuesday — Scheduled Task Setup

Five triggers to create via `create_trigger`. Substitute your own values for
`YOUR_CHANNEL_ID` and adjust cron UTC times if your timezone offset changes
(BST = UTC+1, GMT = UTC+0).

---

## 1. Monday — Dashboard Link Request

**When:** Monday 14:00 BST (13:00 UTC in summer / 14:00 UTC in winter)
**Cron (BST):** `0 13 * * 1`

**Prompt:**
```
It's Monday afternoon. Ask me for this week's SFDC leaderboard dashboard link for PG Tuesday.
Wait for my reply. Once I give you a URL, save this JSON to /root/pg_tuesday_state/dashboard_link.json:
{"link": "<the URL I gave you>", "set_on": "<today's date as YYYY-MM-DD>"}
Confirm back to me that it's saved and what the link is.
```

---

## 2. Tuesday 8am — Kickoff Post

**When:** Tuesday 08:00 BST (07:00 UTC in summer / 08:00 UTC in winter)
**Cron (BST):** `0 7 * * 2`

**Prompt:**
```
It's Tuesday 8am — time to post the PG Tuesday kickoff.

Read /root/pg_tuesday_state/dashboard_link.json.

If the file exists and "set_on" is today or yesterday (within the last 2 days):
  - Extract the link value.
  - Call: Workflow({scriptPath: "/root/pg_tuesday_state/pg_tuesday_comms_workflow.js", args: {step: "kickoff", link: "<the link>"}})

If the file is missing, unreadable, or "set_on" is older than 2 days:
  - Do NOT post to the channel.
  - Send me a push notification: "PG Tuesday kickoff blocked — dashboard link is missing or stale. Please provide it and I'll post manually."
```

---

## 3. Tuesday 11am — Mid-Morning Update

**When:** Tuesday 11:00 BST (10:00 UTC in summer / 11:00 UTC in winter)
**Cron (BST):** `0 10 * * 2`

**Prompt:**
```
Post the PG Tuesday mid-morning leaderboard update.
Call: Workflow({scriptPath: "/root/pg_tuesday_state/pg_tuesday_comms_workflow.js", args: {step: "mid_morning"}})
```

---

## 4. Tuesday 2pm — Final Sprint Update

**When:** Tuesday 14:00 BST (13:00 UTC in summer / 14:00 UTC in winter)
**Cron (BST):** `0 13 * * 2`

**Prompt:**
```
Post the PG Tuesday final-sprint leaderboard update.
Call: Workflow({scriptPath: "/root/pg_tuesday_state/pg_tuesday_comms_workflow.js", args: {step: "final_sprint"}})
```

---

## 5. Tuesday EOD — Wrap-Up

**When:** Tuesday 17:00 BST (16:00 UTC in summer / 17:00 UTC in winter)
**Cron (BST):** `0 16 * * 2`

**Prompt:**
```
Post the PG Tuesday wrap-up leaderboard.
Call: Workflow({scriptPath: "/root/pg_tuesday_state/pg_tuesday_comms_workflow.js", args: {step: "wrap_up"}})
```

---

## Notes

- Cron expressions use UTC. The BST/GMT drift (±1 hour) means the local fire time
  shifts by an hour twice a year — update the cron expressions manually each time
  the clocks change, or accept the drift for those two weeks.
- The state directory must exist: `mkdir -p /root/pg_tuesday_state`
- After creating all five triggers, do a manual test: ask Claude to run the
  11am trigger prompt directly and check that the Salesforce query and Slack post
  both complete without errors before relying on it unattended.
