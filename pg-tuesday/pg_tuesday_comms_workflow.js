/**
 * pg_tuesday_comms_workflow.js
 *
 * PG Tuesday — Weekly Slack Comms Workflow
 * Channel: #pg-lifestyle-emea
 *
 * Called by four scheduled tasks (Routines). The `step` argument controls
 * what gets posted:
 *
 *   kickoff      — 8am Tue  — opening message + dashboard link (no SF query)
 *   mid_morning  — 11am Tue — live Salesforce leaderboard
 *   final_sprint — 2pm Tue  — live Salesforce leaderboard
 *   wrap_up      — EOD Tue  — live Salesforce leaderboard + final score
 *
 * Example call (from a scheduled task):
 *   Workflow({ scriptPath: "/root/pg_tuesday_state/pg_tuesday_comms_workflow.js",
 *              args: { step: "kickoff", link: "https://..." } })
 *
 * ─── BEFORE GOING LIVE ──────────────────────────────────────────────────────
 *  1. Edit CHANNEL below with your channel name and ID (Step 2 of setup guide).
 *  2. Run the DATA_LOGIC queries manually against a real past Tuesday and
 *     cross-check counts with your leaderboard dashboard. This posts @here to
 *     the whole team — accuracy matters before you trust it unattended.
 * ────────────────────────────────────────────────────────────────────────────
 */

export const meta = {
  name: 'pg-tuesday-comms',
  description: 'PG Tuesday Slack comms — live Salesforce leaderboard for EMEA PG channel',
  phases: [
    { title: 'Fetch' },
    { title: 'Post' },
  ],
}

// ── CUSTOMISATION ─────────────────────────────────────────────────────────────
// Replace with your channel's name and ID before creating the scheduled tasks.
// To find the channel_id, ask Claude to run slack_search_channels with the name.
const CHANNEL = '#pg-lifestyle-emea (channel_id: YOUR_CHANNEL_ID_HERE)'
// ─────────────────────────────────────────────────────────────────────────────

// ── DATA_LOGIC ────────────────────────────────────────────────────────────────
// Salesforce Contact fields specific to Samsara's org.
// Update field API names below if your org uses different names.
//
// AE meeting definition:
//   Status__c = 'Demo Scheduled'                — contact is in the right state
//   AND Scheduled_Demo_Date__c = TODAY          — demo is happening today
//   AND Contact_Status_Changed__c = TODAY       — status was set today (prevents
//                                                 stale "Demo Scheduled" records
//                                                 from inflating the count)
//
// ADR transfer definition:
//   ADR_Transfer__c = true                      — transfer flag is set
//   AND ADR_Transfer_Date__c = TODAY            — transferred today
//
// Credit:
//   AE  → Owner.Name
//   ADR → ADR_Transfer_By__r.Name  (User lookup, not a text field)

const AE_SOQL = `
  SELECT Owner.Name, COUNT(Id) meeting_count
  FROM Contact
  WHERE Status__c = 'Demo Scheduled'
    AND Scheduled_Demo_Date__c = TODAY
    AND Contact_Status_Changed__c = TODAY
  GROUP BY Owner.Name
  ORDER BY COUNT(Id) DESC
`.trim()

const ADR_SOQL = `
  SELECT ADR_Transfer_By__c, ADR_Transfer_By__r.Name, COUNT(Id) transfer_count
  FROM Contact
  WHERE ADR_Transfer__c = true
    AND ADR_Transfer_Date__c = TODAY
  GROUP BY ADR_Transfer_By__c, ADR_Transfer_By__r.Name
  ORDER BY COUNT(Id) DESC
`.trim()
// ─────────────────────────────────────────────────────────────────────────────

const DAILY_TARGET = 2

const HEADERS = {
  kickoff:      '🚀 PG Tuesday is LIVE — let\'s fill those calendars! <!here>',
  mid_morning:  '👀 Midday check-in — who\'s on the board?',
  final_sprint: '📞 Afternoon sprint — attack the phones! <!here>',
  wrap_up:      '🏁 That\'s a wrap — final PG Tuesday score!',
}

const CLOSERS = {
  kickoff:      "New logos don't chase themselves. Let's go.",
  mid_morning:  "Pipelines are built on Tuesdays like this.",
  final_sprint: "Champions make calls when it's hard. Be a champion.",
  wrap_up:      "The scoreboard doesn't lie. Great work today, EMEA — see you next Tuesday! 🎯",
}

function indicator(count) {
  if (count > DAILY_TARGET) return '🔥'
  if (count === DAILY_TARGET) return '✅'
  return '▓'.repeat(count) + '░'.repeat(DAILY_TARGET - count)
}

function formatLeaderboard(rows) {
  if (!rows || rows.length === 0) return '_No activity yet — get on those phones!_'
  return rows
    .map((r, i) => `${i + 1}. ${r.name} — ${r.count} ${indicator(r.count)}`)
    .join('\n')
}

// ─────────────────────────────────────────────────────────────────────────────

const step = args.step
const dashboardLink = args.link || null
const linkLine = dashboardLink ? `📊 *Dashboard:* ${dashboardLink}` : ''

const RECORD_SCHEMA = {
  type: 'object',
  required: ['records'],
  properties: {
    records: {
      type: 'array',
      items: {
        type: 'object',
        required: ['name', 'count'],
        properties: {
          name:  { type: 'string' },
          count: { type: 'integer' },
        },
      },
    },
    error: { type: 'string' },
  },
}

// ── KICKOFF ───────────────────────────────────────────────────────────────────
// No Salesforce query at 8am — just post the opening message and dashboard link.

if (step === 'kickoff') {
  phase('Post')

  const linkSection = dashboardLink
    ? `${linkLine}\n\nLeaderboard updates follow at 11am, 2pm, and EOD.`
    : '⚠️ _(No dashboard link this week — check with your manager.)_\n\nLeaderboard updates follow at 11am, 2pm, and EOD.'

  await agent(
    `Post this exact message to ${CHANNEL} using the mcp__Slack__slack_send_message tool.
Send it exactly as written below, preserving all formatting and line breaks.

---
${HEADERS.kickoff}

${linkSection}

AEs: get those demos booked. ADRs: get those transfers in. Every contact counts today.

_${CLOSERS.kickoff}_
---`,
    { label: 'post:kickoff', phase: 'Post' }
  )

} else {
  // ── LEADERBOARD STEPS (mid_morning / final_sprint / wrap_up) ────────────────
  // Query Salesforce for AE meetings and ADR transfers in parallel, then post.

  phase('Fetch')

  const [aeResult, adrResult] = await parallel([
    () => agent(
      `Query Salesforce using the mcp__Salesforce__execute_soql_query tool with this exact SOQL:

${AE_SOQL}

Extract each record's AE name from the Owner.Name field and the count from the meeting_count field.
Return a JSON object: {"records": [{"name": "Alice Jones", "count": 3}, ...]}
If no records, return {"records": []}.
If the query fails, return {"records": [], "error": "<error message>"}.`,
      { label: 'fetch:ae-meetings', phase: 'Fetch', schema: RECORD_SCHEMA }
    ),
    () => agent(
      `Query Salesforce using the mcp__Salesforce__execute_soql_query tool with this exact SOQL:

${ADR_SOQL}

Extract each record's ADR name from the ADR_Transfer_By__r.Name field and the count from the transfer_count field.
Return a JSON object: {"records": [{"name": "Jane Smith", "count": 2}, ...]}
If no records, return {"records": []}.
If the query fails, return {"records": [], "error": "<error message>"}.`,
      { label: 'fetch:adr-transfers', phase: 'Fetch', schema: RECORD_SCHEMA }
    ),
  ])

  const aeRows  = (aeResult  && aeResult.records)  || []
  const adrRows = (adrResult && adrResult.records) || []

  if (aeResult  && aeResult.error)  log(`WARNING — AE query failed: ${aeResult.error}`)
  if (adrResult && adrResult.error) log(`WARNING — ADR query failed: ${adrResult.error}`)

  const totalAE  = aeRows.reduce((s, r)  => s + r.count, 0)
  const totalADR = adrRows.reduce((s, r) => s + r.count, 0)
  const grandTotal = totalAE + totalADR
  const totalReps  = aeRows.length + adrRows.length
  const target     = totalReps * DAILY_TARGET
  const pct        = target > 0 ? Math.round((grandTotal / target) * 100) : 0

  const aeLb  = formatLeaderboard(aeRows)
  const adrLb = formatLeaderboard(adrRows)
  const header = HEADERS[step]  || HEADERS.mid_morning
  const closer = CLOSERS[step]  || CLOSERS.mid_morning

  const errorNote = (aeResult && aeResult.error) || (adrResult && adrResult.error)
    ? '\n⚠️ _Some data may be missing due to a query error — check the workflow logs._'
    : ''

  phase('Post')

  await agent(
    `Post this exact message to ${CHANNEL} using the mcp__Slack__slack_send_message tool.
Send it exactly as written below, preserving all formatting and line breaks.

---
${header}

*🗓 AEs — Demos Booked Today*
${aeLb}

*📋 ADRs — Transfers Today*
${adrLb}

*Team total: ${grandTotal}/${target} — ${pct}% to target*
${linkLine}${errorNote}

_${closer}_
---`,
    { label: `post:${step}`, phase: 'Post' }
  )
}
