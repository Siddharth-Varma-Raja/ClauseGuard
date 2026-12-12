import type { ActionList, Analysis, Clause, Status, TopAction } from "./notice-types";

export const SAMPLE_ID = "sample";
export const SAMPLE_UPDATED_ID = "sample-v2";

export function isSampleId(id: string) {
  return id === SAMPLE_ID || id === SAMPLE_UPDATED_ID;
}

export const SAMPLE_ANSWER =
  "This is a sample lease, so questions aren't answered here. Upload your own lease and you can ask ClauseGuard about any clause in it.";

export const SAMPLE_PARTIES = {
  date: "14th day of November 2026",
  landlord: "DECLAN WALSH of 3 Seafield Avenue, Clontarf, Dublin 3",
  tenant: "AOIFE BYRNE of 27 Main Street, Ennis, County Clare",
  premises: "Apartment 4, 12 Harbour View, North Wall Quay, Dublin 1",
};

const LAW = [{ kind: "law", title: "Residential Tenancies Acts 2004 to 2022" }];

function clause(number: number, title: string, status: Status, page: number, text: string, explanation: string, reason = "", nextSteps: string[] = []): Clause {
  return {
    id: `sample-${number}`,
    number: String(number),
    title,
    text,
    page,
    status,
    confidence: "high",
    explanation,
    reason,
    nextSteps,
    sources: status === "red" || status === "amber" ? LAW : [],
    reviewed: false,
  };
}

const CLAUSES = [
  clause(
    1,
    "Interpretation",
    "grey",
    1,
    'In this Agreement, unless the context otherwise requires, "the Premises" means the dwelling described above together with the fixtures, fittings and contents listed in the Inventory annexed hereto; "the Term" means the period set out in Clause 2; "the Rent" means the sum set out in Clause 3; and words importing the singular shall include the plural and vice versa. Any obligation on the Tenant not to do any act or thing shall include an obligation not to permit or suffer such act or thing to be done.',
    "Explains the words used in the rest of the lease.",
  ),
  clause(
    2,
    "Term",
    "green",
    1,
    "The Landlord hereby lets and the Tenant hereby takes the Premises for a fixed term of twelve (12) months commencing on the 1st day of December 2026 and expiring on the 30th day of November 2027, subject to the provisions for earlier determination contained herein.",
    "The lease runs for 12 months, from 1 December 2026 to 30 November 2027.",
    "A clear start date and length is normal.",
  ),
  clause(
    3,
    "Rent",
    "green",
    1,
    "The Tenant shall pay to the Landlord the yearly rent of twenty-two thousand two hundred euro (€22,200) payable by equal monthly instalments of one thousand eight hundred and fifty euro (€1,850) in advance on the first day of each calendar month by standing order to such account as the Landlord may from time to time nominate in writing, without any deduction, set-off or counterclaim whatsoever.",
    "You pay €1,850 on the 1st of every month by standing order.",
    "A clear amount, date and payment method is normal.",
  ),
  clause(
    4,
    "Deposit and Rent in Advance",
    "red",
    1,
    "Prior to the commencement of the Term the Tenant shall pay to the Landlord a security deposit equivalent to three (3) months' Rent, being the sum of five thousand five hundred and fifty euro (€5,550) (\"the Deposit\"), together with Rent in advance for the first two (2) months of the Term. The Deposit shall be held by the Landlord as security for the performance of the Tenant's covenants and may be applied by the Landlord in or towards any loss, cost or expense sustained by the Landlord, and shall not bear interest.",
    "Before you move in you'd pay a €5,550 deposit (three months' rent) plus two months' rent in advance, €9,250 in total.",
    "In Ireland a deposit can't be more than one month's rent, and a landlord can't ask for more than one month's rent in advance.",
    ["Ask for the deposit to be one month's rent, €1,850.", "Ask to pay only the first month's rent in advance.", "Don't pay more than that up front."],
  ),
  clause(
    5,
    "Use of the Premises",
    "green",
    2,
    "The Tenant shall use the Premises as a single private dwelling only and shall not carry on or permit to be carried on any trade, business or profession upon the Premises, nor do anything which may be or become a nuisance or annoyance to the Landlord or to the occupiers of any adjoining premises.",
    "You can only use the apartment as your home, not for a business, and shouldn't disturb the neighbours.",
    "This is a normal condition.",
  ),
  clause(
    6,
    "Repair and Maintenance",
    "red",
    2,
    "The Tenant shall at the Tenant's own expense keep the interior and exterior of the Premises, including without limitation the roof, external walls, windows, drains, boiler, heating and electrical installations, in good and substantial repair and condition throughout the Term, fair wear and tear excepted, and shall make good any defect within fourteen (14) days of being requested to do so by the Landlord.",
    "You would have to pay for all repairs, including the roof, walls, boiler, heating and wiring.",
    "Repairs to the structure and to things like heating, plumbing and wiring are the landlord's responsibility. You're only responsible for damage beyond normal wear and tear.",
    ["Ask for this to cover only damage you or your visitors cause.", "Ask for the landlord's repair duties to be written in."],
  ),
  clause(
    7,
    "Access",
    "red",
    2,
    "The Tenant shall permit the Landlord and the Landlord's agents, workmen and prospective purchasers or tenants, with or without appliances, to enter upon the Premises at all times and without prior notice for the purposes of inspecting the state of repair thereof, carrying out any works the Landlord considers necessary, or for any other reasonable purpose.",
    "The landlord, workers or people viewing the apartment could come in at any time without warning you.",
    "You have the right to peaceful use of your home. Apart from emergencies, the landlord should arrange visits with you in advance.",
    ["Ask for the clause to say visits are arranged with you in advance, except in an emergency."],
  ),
  clause(
    8,
    "Rent Review",
    "amber",
    2,
    "The Rent may be reviewed by the Landlord from time to time at the Landlord's absolute discretion, and the Tenant shall pay any revised Rent notified by the Landlord in writing from the date specified in such notice.",
    "The landlord could raise the rent whenever they decide, by any amount.",
    "There are legal limits on how often rent can be reviewed, how much notice you get, and in Rent Pressure Zones like Dublin, how much it can go up.",
    ["Ask for the clause to say rent reviews follow the Residential Tenancies Acts.", "Ask how often the rent will be reviewed."],
  ),
  clause(
    9,
    "Outgoings",
    "green",
    3,
    "The Tenant shall pay all charges for electricity, gas, refuse collection, telephone and broadband services supplied to the Premises during the Term, and shall transfer such accounts into the Tenant's name on or before the commencement of the Term.",
    "You pay the household bills and put them in your name.",
    "This is normal.",
  ),
  clause(
    10,
    "Occupation and Visitors",
    "amber",
    3,
    "The Tenant shall not permit any person other than the Tenant to reside at or occupy the Premises, and shall not permit any visitor to remain overnight on more than two (2) consecutive nights or more than six (6) nights in any calendar month, without the prior written consent of the Landlord.",
    "Guests can't stay more than two nights in a row or six nights a month without the landlord's written permission.",
    "Limits on who lives there are normal, but this one is strict about ordinary guests.",
    ["Ask if the overnight guest limit can be removed or relaxed."],
  ),
  clause(
    11,
    "Animals",
    "amber",
    3,
    "The Tenant shall not keep or permit to be kept any dog, cat, bird or other animal of any kind on the Premises.",
    "You can't keep any pets.",
    "This is allowed, but worth asking about if you have a pet.",
    ["Ask if a small pet is ok and get the answer in writing."],
  ),
  clause(
    12,
    "Yielding Up",
    "amber",
    3,
    "At the expiration or sooner determination of the Term the Tenant shall yield up the Premises in the same state of repair and decoration as at the commencement of the Term, and the Tenant hereby agrees that a professional cleaning charge of four hundred euro (€400) shall be deducted from the Deposit irrespective of the condition of the Premises.",
    "€400 will be taken from your deposit for cleaning when you leave, even if you leave the apartment spotless.",
    "A deposit can only be kept for rent or bills you owe, or damage beyond normal wear and tear. A fixed charge taken no matter what may not be allowed.",
    ["Ask for the fixed €400 cleaning charge to be removed."],
  ),
  clause(
    13,
    "Determination by the Tenant",
    "amber",
    4,
    "Should the Tenant wish to terminate this Agreement prior to the expiry of the Term, the Tenant shall give not less than three (3) months' notice in writing to the Landlord and shall remain liable for the Rent until such time as a replacement tenant acceptable to the Landlord has taken occupation of the Premises.",
    "To leave early you'd give three months' notice and keep paying rent until the landlord finds a new tenant they accept.",
    "The notice you have to give depends on how long you've lived there and may be shorter than this. Leaving a fixed term early has its own rules.",
    ["Check the notice period that applies to how long you've lived there.", "Ask how ending the lease early would work in practice."],
  ),
  clause(
    14,
    "Disputes",
    "red",
    4,
    "Any dispute or difference arising between the parties in connection with this Agreement shall be referred to and determined by an arbitrator appointed by the Landlord, whose decision shall be final and binding, and the Tenant hereby waives any right to refer such dispute to the Residential Tenancies Board or any court.",
    "Any disagreement would be decided by someone the landlord picks, and you'd give up your right to go to the RTB.",
    "Your right to bring a dispute to the Residential Tenancies Board comes from the law. A lease can't take it away.",
    ["Ask for this clause to be removed.", "Know that you can still contact the RTB if a dispute comes up."],
  ),
  clause(
    15,
    "Landlord's Covenants",
    "green",
    4,
    "The Landlord covenants with the Tenant that the Tenant, paying the Rent and observing the covenants herein, shall peaceably hold and enjoy the Premises during the Term, and that the Landlord shall insure the building and register this tenancy with the Residential Tenancies Board.",
    "The landlord promises you can live there in peace, will insure the building and will register the tenancy with the RTB.",
    "These are normal landlord promises.",
  ),
  clause(
    16,
    "Notices",
    "green",
    5,
    "Any notice required to be served hereunder shall be in writing and shall be sufficiently served if delivered by hand or sent by registered post to the party at the address set out above, or to such other address as that party may notify in writing.",
    "Formal notices must be in writing and delivered by hand or registered post.",
    "This is normal.",
  ),
  clause(
    17,
    "Governing Law",
    "grey",
    5,
    "This Agreement shall be governed by and construed in accordance with the laws of Ireland.",
    "Irish law applies to this lease.",
  ),
];

const SAMPLE_TOPICS: Record<string, string> = {
  "4": "deposit",
  "6": "repairs",
  "7": "access",
  "8": "rent_review",
  "9": "fees",
  "12": "fees",
  "13": "notice_period",
};

for (const c of CLAUSES) c.topic = SAMPLE_TOPICS[c.number] ?? "other";

function quote(number: number) {
  const text = CLAUSES[number - 1].text;
  return { clause: String(number), quote: text.length > 200 ? `${text.slice(0, 200).trimEnd()}…` : text };
}

const ACTION_LIST: ActionList = {
  tenant_must: [quote(3), quote(4), quote(6), quote(9), quote(12), quote(13)],
  not_allowed: [quote(5), quote(10), quote(11)],
  charges: [quote(3), quote(4), quote(12)],
  landlord_must: [quote(15)],
  landlord_may: [quote(4), quote(7), quote(8)],
  tenant_may: [quote(13)],
  ending_lease: [quote(12), quote(13)],
  unpaid_rent: [],
};

const TOP_ACTIONS: TopAction[] = [
  { ...quote(3), group: "charges" },
  { ...quote(5), group: "not_allowed" },
  { ...quote(4), group: "tenant_must" },
  { ...quote(13), group: "ending_lease" },
  { ...quote(7), group: "landlord_may" },
];

export const SAMPLE_LEASE: Analysis = {
  id: SAMPLE_ID,
  fileName: "Sample lease - 12 Harbour View",
  createdAt: "2026-11-01T10:00:00Z",
  propertyAddress: null,
  counts: { red: 4, amber: 5, green: 6, grey: 2 },
  monthlyRentCents: 185000,
  depositCents: 555000,
  tenancyStart: "2026-12-01",
  tenancyEnd: "2027-11-30",
  termMonths: 12,
  pageCount: 5,
  clauses: CLAUSES,
  actionList: ACTION_LIST,
  topActions: TOP_ACTIONS,
};

function countStatuses(clauses: Clause[]) {
  return {
    red: clauses.filter((c) => c.status === "red").length,
    amber: clauses.filter((c) => c.status === "amber").length,
    green: clauses.filter((c) => c.status === "green").length,
    grey: clauses.filter((c) => c.status === "grey").length,
  };
}

const UPDATED_CLAUSES: Record<string, Partial<Clause>> = {
  "4": {
    status: "green",
    text: "Prior to the commencement of the Term the Tenant shall pay to the Landlord a security deposit equivalent to one (1) month's Rent, being the sum of one thousand eight hundred and fifty euro (€1,850) (\"the Deposit\"), together with Rent in advance for the first month of the Term. The Deposit shall be held by the Landlord as security for the performance of the Tenant's covenants and may be applied by the Landlord in or towards any loss, cost or expense sustained by the Landlord.",
    explanation: "You'd pay a €1,850 deposit plus one month's rent in advance.",
    reason: "One month's deposit and one month's rent in advance is within the limit.",
    nextSteps: [],
    sources: [],
  },
  "6": {
    status: "amber",
    text: "The Tenant shall at the Tenant's own expense keep the interior of the Premises in good repair and condition throughout the Term, fair wear and tear excepted, and shall make good any defect within fourteen (14) days of being requested to do so by the Landlord.",
    explanation: "You'd now only pay for repairs inside the apartment, not the roof, walls, boiler or wiring.",
    reason: "Better, but it doesn't say who pays for faults that aren't your fault, and it doesn't list the landlord's repair duties.",
    nextSteps: ["Ask for this to cover only damage you or your visitors cause."],
  },
};

const NEW_CLAUSE = clause(
  18,
  "Administration Fee",
  "red",
  5,
  "The Tenant shall pay to the Landlord an administration fee of five hundred euro (€500) upon the signing of this Agreement, and a further fee of two hundred and fifty euro (€250) upon any renewal of the Term.",
  "You'd pay €500 when you sign, and €250 every time the lease is renewed.",
  "This wasn't in the last version. A charge like this may not be allowed, so check it before you sign.",
  ["Ask what this fee is for, and ask for it to be removed."],
);

const UPDATED_CLAUSE_LIST: Clause[] = [
  ...CLAUSES.filter((c) => c.number !== "14").map((c) => ({ ...c, ...UPDATED_CLAUSES[c.number] })),
  NEW_CLAUSE,
].map((c) => ({ ...c, id: `sample-v2-${c.number}` }));

const SAMPLE_UPDATED_LEASE: Analysis = {
  ...SAMPLE_LEASE,
  id: SAMPLE_UPDATED_ID,
  createdAt: "2026-11-15T10:00:00Z",
  depositCents: 185000,
  counts: countStatuses(UPDATED_CLAUSE_LIST),
  clauses: UPDATED_CLAUSE_LIST,
};

const SAMPLE_VERSIONS = [
  { id: SAMPLE_ID, version: 1, createdAt: SAMPLE_LEASE.createdAt, counts: SAMPLE_LEASE.counts },
  { id: SAMPLE_UPDATED_ID, version: 2, createdAt: SAMPLE_UPDATED_LEASE.createdAt, counts: SAMPLE_UPDATED_LEASE.counts },
];

let sampleUpdateAdded = false;

export function getSampleLease(id: string): Analysis {
  if (id === SAMPLE_UPDATED_ID) {
    sampleUpdateAdded = true;
    return { ...SAMPLE_UPDATED_LEASE, version: 2, versionCount: 2, versions: SAMPLE_VERSIONS };
  }
  if (sampleUpdateAdded) return { ...SAMPLE_LEASE, version: 1, versionCount: 2, versions: SAMPLE_VERSIONS };
  return { ...SAMPLE_LEASE, version: 1, versionCount: 1, versions: SAMPLE_VERSIONS.slice(0, 1) };
}

const SAMPLE_ASKS: Record<string, string> = {
  "4": "The deposit is three months' rent, plus two months in advance. I understand the limit is one month for each, so could the deposit be changed to €1,850 with one month's rent in advance?",
  "6": "This makes me responsible for all repairs, including the roof, boiler and wiring. Could it be limited to damage caused by me or my visitors, with your repair duties written in?",
  "7": "This allows entry at any time without notice. Could it say that visits will be arranged with me in advance, except in an emergency?",
  "8": "This allows rent reviews at any time. Could it say that reviews will follow the Residential Tenancies Acts?",
  "10": "Could the limit on overnight guests be removed or relaxed?",
  "11": "Would a small pet be possible? I'd be happy to confirm the details in writing.",
  "12": "This takes a fixed €400 cleaning charge from the deposit. Could this be removed?",
  "13": "Could we confirm how ending the lease early would work, and the notice period that applies?",
  "14": "This would stop me from going to the RTB with a dispute. As I understand that right comes from the law, could this clause be removed?",
  "18": "This is new in the latest version. Could you explain what the €500 fee is for, and could it be removed?",
};

export function sampleLandlordEmail(clauses: Clause[]) {
  const points = clauses
    .map((c) => `- Clause ${c.number} (${c.title}): ${SAMPLE_ASKS[c.number] ?? "Could we talk about this clause?"}`)
    .join("\n");

  return {
    subject: "Questions about my lease before signing",
    body: `Dear [Landlord Name],\n\nThank you for sending the lease for [Property Address]. I've read it carefully and I'm looking forward to the tenancy, but I'd like to talk through a few clauses before I sign:\n\n${points}\n\nI understand some of these may simply be standard wording, and I'd be glad to discuss them. Could you let me know your thoughts, and send an updated copy if you're happy to make these changes?\n\nKind regards,\n[Your Name]`,
  };
}
