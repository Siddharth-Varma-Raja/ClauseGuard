export type TourStep = {
  target: string;
  title: string;
  text: string;
};

const PHOTO_STEPS: TourStep[] = [
  {
    target: "photo-pages",
    title: "Your pages",
    text: "Each photo is one page. Use the arrows to put them in order, or the bin to remove one. Select a page to see it full size.",
  },
  {
    target: "photo-preview",
    title: "Check each photo",
    text: "Select the preview to open it full size and zoom in. Make sure every word is clear.",
  },
  {
    target: "photo-add",
    title: "Add more pages",
    text: "Take another photo, or add photos you already have.",
  },
  {
    target: "photo-check",
    title: "Check my lease",
    text: "When the pages are in order, start the check. We join the photos into one file first.",
  },
];

export const DASHBOARD_TOUR: TourStep[] = [
  {
    target: "spotlight",
    title: "Tenancy snapshot",
    text: "Your rent, deposit, lease end date and check result at a glance.",
  },
  {
    target: "action-list",
    title: "Action list",
    text: "Things to do, most urgent first. The coloured edge shows how soon.",
  },
  {
    target: "my-leases",
    title: "My leases",
    text: "Your latest leases and what each check found. Select one to open it.",
  },
  {
    target: "timeline-strip",
    title: "Your timeline",
    text: "Your upcoming dates in order. Select one to open it in the timeline.",
  },
  {
    target: "tour-button",
    title: "Replay the tour",
    text: "Select the ? button any time to take this tour again.",
  },
];

export const NEW_USER_TOUR: TourStep[] = [
  {
    target: "upload-box",
    title: "Start here",
    text: "Add your lease here. We check every clause against Irish tenancy law before you sign.",
  },
  ...PHOTO_STEPS,
  {
    target: "features",
    title: "Everything else",
    text: "Not ready? Try the sample lease, check a landlord's notice or add your dates.",
  },
  {
    target: "tour-button",
    title: "Replay the tour",
    text: "Select the ? button any time to take this tour again.",
  },
];

export const LEASES_TOUR: TourStep[] = [
  {
    target: "lease-list",
    title: "Your leases",
    text: "Every lease you've checked. Select one to see its full review.",
  },
];

export const UPLOAD_TOUR: TourStep[] = [
  {
    target: "upload-box",
    title: "Upload your lease",
    text: "Add a PDF or Word file here. Only have a paper copy? Choose Use photos and take a picture of each page.",
  },
  ...PHOTO_STEPS,
  {
    target: "tour-button",
    title: "Replay the tour",
    text: "Select the ? button any time to take this tour again.",
  },
];

export const HOME_TOUR: TourStep[] = [
  {
    target: "hero",
    title: "Welcome to ClauseGuard",
    text: "Understand your Irish lease before you sign, in plain English.",
  },
  {
    target: "get-started",
    title: "Get started",
    text: "Create a free account to check your first lease.",
  },
  {
    target: "how-it-works",
    title: "How it works",
    text: "Three simple steps: upload, review, understand.",
  },
  {
    target: "faq",
    title: "Questions answered",
    text: "Is it legal advice? Who sees my lease? Open a question to read the answer.",
  },
];

export const REVIEW_TOUR: TourStep[] = [
  {
    target: "verdict-banner",
    title: "Your overall result",
    text: "Your lease's overall rating, and how many flagged clauses you've reviewed.",
  },
  {
    target: "rating-tiles",
    title: "Clauses by rating",
    text: "Clauses sorted by risk. Select a colour to see those clauses.",
  },
  {
    target: "key-details",
    title: "Key lease details",
    text: "Important terms from your lease, extracted and explained.",
  },
  {
    target: "clause-cards",
    title: "Clauses to look at",
    text: "Each card explains a clause in plain English and shows its page. Select one to open it.",
  },
  {
    target: "issues-checked",
    title: "Track your progress",
    text: "Shows how many flagged clauses you've marked as reviewed. Check next takes you to the next one.",
  },
  {
    target: "view-switch",
    title: "Summary, full lease or actions",
    text: "Switch to the full lease to read it page by page.",
  },
  {
    target: "view-full-report",
    title: "Full report",
    text: "Download or print your review to share with your landlord.",
  },
  {
    target: "email-landlord",
    title: "Email your landlord",
    text: "Pick clauses to raise and we'll draft an email you can edit and send.",
  },
  {
    target: "upload-updated",
    title: "Got an updated lease?",
    text: "Upload a new version to see exactly what changed.",
  },
  {
    target: "ask-clauseguard",
    title: "Ask a question",
    text: "Ask anything about your lease and get an answer in plain English.",
  },
];

export const TIMELINE_TOUR: TourStep[] = [
  {
    target: "timeline-summary",
    title: "Your tenancy timeline",
    text: "Your important dates, and how far into your tenancy you are.",
  },
  {
    target: "event-list",
    title: "Your dates",
    text: "Upcoming dates, grouped by week and month. Select one for more options.",
  },
  {
    target: "add-to-calendar",
    title: "Get reminders",
    text: "Add your dates to your own calendar so it reminds you.",
  },
  {
    target: "add-event",
    title: "Add a date",
    text: "Add your own dates, such as an inspection or a rent payment.",
  },
]

export const NOTICES_FORM_TOUR: TourStep[] = [
  {
    target: "notice-intro",
    title: "Check a notice",
    text: "Check a landlord's notice, like a rent increase or notice to leave, against Irish rules.",
  },
  {
    target: "notice-start",
    title: "Choose the notice",
    text: "Pick what the notice is about.",
  },
  {
    target: "notice-lease",
    title: "Link your lease",
    text: "Pick a lease you uploaded and we'll fill in your rent and start date.",
  },
  {
    target: "previous-checks",
    title: "Your past checks",
    text: "Open an earlier check to see its result again.",
  },
]

export const NOTICE_DETAILS_TOUR: TourStep[] = [
  {
    target: "notice-start",
    title: "Fill in the details",
    text: "Enter the dates and amounts from the notice. Pick Not sure if you don't know.",
  },
  {
    target: "notice-numbers",
    title: "Your numbers",
    text: "This updates as you type. We check everything when you press Check this notice.",
  },
]

export const REVIEW_LEASE_TOUR: TourStep[] = [
  {
    target: "lease-tabs",
    title: "Lease or issues",
    text: "Read the whole lease, or switch to Issues to see only the flagged clauses.",
  },
  {
    target: "annotated-lease",
    title: "Your lease, page by page",
    text: "Each clause is highlighted in its risk colour. Select one to see what it means.",
  },
  {
    target: "scroll-markers",
    title: "Issue markers",
    text: "Each coloured line marks an issue on this page. Select one to jump to it.",
  },
  {
    target: "clause-details",
    title: "Clause explained",
    text: "What the clause means, why it was flagged, and what you can do.",
  },
];

export const SAMPLE_TOUR: TourStep[] = [
  {
    target: "key-details",
    title: "Found straight away",
    text: "This deposit is three months' rent. In Ireland the limit is one month, so it's flagged first.",
  },
  {
    target: "clause-cards",
    title: "Every problem in plain English",
    text: "These clauses are worth raising. Open one to see why and what to say.",
  },
  {
    target: "sample-own",
    title: "Now try yours",
    text: "That's how ClauseGuard works. Now check your own lease the same way.",
  },
];


export const REVIEW_ACTIONS_TOUR: TourStep[] = [
  {
    target: "lease-actions",
    title: "Your action list",
    text: "What your lease says you must do, can't do or may do, grouped by topic. Open a group to see each point and its page.",
  },
];


export const NOTICE_RESULT_TOUR: TourStep[] = [
  {
    target: "notice-result",
    title: "Your result",
    text: "Whether the notice looks valid. Draft a reply to your landlord from here.",
  },
  {
    target: "notice-tabs",
    title: "Result sections",
    text: "Switch between the checks, key dates and next steps.",
  },
  {
    target: "notice-checks",
    title: "What we checked",
    text: "Each rule the notice was checked against, and what we found.",
  },
  {
    target: "notice-dates",
    title: "Key dates",
    text: "Deadlines from the notice. Add them to your timeline so you don't miss them.",
  },
  {
    target: "notice-steps",
    title: "Next steps",
    text: "What to do now, in order.",
  },
];


const REPORT_TABS: TourStep = {
  target: "report-tabs",
  title: "Read it in order",
  text: "The report is split into four sections.",
};

export const REPORT_TOURS: Record<string, TourStep[]> = {
  overview: [
    REPORT_TABS,
    {
      target: "report-verdict",
      title: "The short answer",
      text: "Whether to sign now, and how many of the issues you've checked.",
    },
    {
      target: "report-next",
      title: "What to do next",
      text: "Three steps to follow in order: check the issues, email your landlord, get free advice if unsure.",
    },
    {
      target: "report-found",
      title: "What we found",
      text: "How many clauses got each label. Select one to see those clauses.",
    },
    {
      target: "report-issues",
      title: "The issues in plain English",
      text: "Each high-risk clause explained. Open one in Lease viewer to see it in your lease.",
    },
    {
      target: "report-download",
      title: "Download PDF",
      text: "Save or print the full report to keep or share.",
    },
  ],
  details: [
    {
      target: "report-facts",
      title: "Key facts",
      text: "The rent, deposit, dates and other terms we found.",
    },
    {
      target: "report-dates",
      title: "Key dates",
      text: "Important dates from your lease. Add them to your timeline to get reminders.",
    },
  ],
  actions: [
    {
      target: "lease-actions",
      title: "Your action list",
      text: "What your lease says you must do, can't do or may do, grouped by topic.",
    },
  ],
  all: [
    {
      target: "report-filter",
      title: "Filter by rating",
      text: "Show only the clauses with one rating.",
    },
    {
      target: "report-clauses",
      title: "Every clause",
      text: "All clauses in order, with their rating. Select one to open it in Lease viewer.",
    },
  ],
};


export const REVIEW_CHANGES_TOUR: TourStep[] = [
  {
    target: "changes-summary",
    title: "What changed",
    text: "How the high and medium risk counts moved between the two versions of your lease.",
  },
  {
    target: "changes-email",
    title: "Email what's left",
    text: "Raise the issues that are still in the new version with your landlord.",
  },
  {
    target: "changes-list",
    title: "Changed clauses",
    text: "Each clause that changed, with the old and new wording side by side.",
  },
  {
    target: "changes-same",
    title: "Everything else",
    text: "How many clauses are word for word the same as before.",
  },
];