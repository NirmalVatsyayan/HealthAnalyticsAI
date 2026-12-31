// The notifications page: one instruction in English, a personal message for every user.
//
// 1. Filters pick who gets the message.
// 2. An instruction says what the message is about. The LLM writes a separate message for
//    each user, in their preferred language (see backend/notifications.py).
// 3. Preview 5 messages first, then write them for everyone (up to 500 per run).
// Each run is saved as a campaign. Nothing is sent: download the CSV for a messaging service.
// Uses common.js and filters.js.

const campaignList = document.getElementById("campaigns");
const page = document.getElementById("notifications");
const MAX_USERS = 500; // the same limit as MAX_USERS in backend/notifications.py

const CHANNELS = [
  ["whatsapp", "WhatsApp (up to 400 characters)"],
  ["sms", "SMS (up to 160 characters)"],
  ["push", "Push notification (up to 120 characters)"],
];
const LANGUAGES = [
  ["preferred", "Each user's preferred language"],
  ["english", "English for everyone"],
];

// --- Campaigns in the sidebar ---------------------------------------------------------------

async function renderCampaignList(openId = null) {
  const campaigns = await getJson("campaigns");
  campaignList.textContent = "";
  if (campaigns.length === 0) campaignList.append(element("p", "No campaigns yet.", "empty"));
  for (const campaign of campaigns) {
    const item = element("div", "", campaign.id === openId ? "conversation current" : "conversation");
    const open = element("button", campaign.name, "open");
    open.title = `${campaign.name} (${campaign.message_count} messages)`;
    open.onclick = () => openCampaign(campaign.id);
    item.append(open);
    campaignList.append(item);
  }
}

async function openCampaign(id) {
  const campaign = await getJson(`campaigns/${id}`);
  renderCampaignList(id);
  page.textContent = "";

  const remove = element("button", "Delete campaign", "secondary");
  remove.onclick = async () => {
    if (!confirm(`Delete the campaign "${campaign.name}" and its messages?`)) return;
    await deleteJson(`campaigns/${id}`);
    renderCampaignList();
    newCampaign();
  };
  const header = element("div", "", "page-header");
  header.append(element("h2", campaign.name), remove);

  const facts = rowsTable([
    { "": "Users", value: describeFilters(campaign.filters) },
    { "": "Instruction", value: campaign.instruction },
    { "": "Channel", value: CHANNELS.find(([key]) => key === campaign.channel)[1] },
    { "": "Language", value: LANGUAGES.find(([key]) => key === campaign.language)[1] },
    { "": "Written", value: new Date(campaign.created_at).toLocaleString() },
    { "": "Messages", value: `${campaign.messages.length} of ${campaign.matching_users} matching users` },
  ]);
  page.append(header, facts, messagesResult(campaign.messages, campaign.name));
}

// --- A new campaign -------------------------------------------------------------------------

async function newCampaign() {
  renderCampaignList();
  page.textContent = "";
  page.append(element("h2", "New campaign"));

  const who = stepCard(1, "Who gets the message");
  const filters = new FilterForm(who.body, () => {}, who.head);

  const what = stepCard(2, "The message");
  const instruction = element("textarea", "", "instruction");
  instruction.rows = 4;
  instruction.placeholder =
    "e.g. Invite them to our free 20-minute yoga session for back pain on Saturday at 7 am. Mention one of their goals if it fits.";
  const channel = select(CHANNELS);
  const language = select(LANGUAGES);
  const name = element("input");
  name.placeholder = "Optional";
  const settings = element("div", "", "fields");
  settings.append(field("Channel", channel), field("Language", language), field("Campaign name", name));
  what.body.append(field("Instruction, in English", instruction), settings);

  const write = stepCard(3, "Preview and write");
  const previewButton = element("button", "Preview 5 messages", "secondary");
  const generateButton = element("button", "Write messages for all matching users");
  const buttons = element("div", "", "buttons");
  buttons.append(previewButton, generateButton);
  const result = element("div", "", "notification-result");
  write.body.append(buttons, result);
  page.append(who.card, what.card, write.card);

  const request = () => ({
    filters: filters.value,
    instruction: instruction.value.trim(),
    channel: channel.value,
    language: language.value,
    name: name.value.trim(),
  });
  const setBusy = (busy) => (previewButton.disabled = generateButton.disabled = busy);
  const needsInstruction = () => {
    if (instruction.value.trim()) return false;
    result.textContent = "Please write an instruction first.";
    result.className = "notification-result error";
    instruction.focus();
    return true;
  };

  previewButton.onclick = async () => {
    if (needsInstruction()) return;
    setBusy(true);
    result.className = "notification-result";
    result.textContent = "Writing 5 messages…";
    try {
      const preview = await postJson("notifications/preview", request());
      result.textContent = "";
      result.append(element("p", `Preview: ${preview.messages.length} of ${preview.matching_users} users`, "muted"));
      for (const [i, message] of preview.messages.entries()) result.append(messageCard(message, preview.profiles[i], channel.value));
    } catch (error) {
      result.textContent = error.message;
      result.className = "notification-result error";
    }
    setBusy(false);
  };

  generateButton.onclick = async () => {
    if (needsInstruction()) return;
    const count = filters.matching ?? 0;
    const writing = Math.min(count, MAX_USERS);
    const more = count > MAX_USERS ? ` Only the first ${MAX_USERS} of ${count} matching users get one.` : "";
    if (writing === 0) {
      result.textContent = "No users match these filters.";
      result.className = "notification-result error";
      return;
    }
    const messages = writing === 1 ? "1 personal message" : `${writing} personal messages`;
    if (!confirm(`Write ${messages} with the LLM?${more} This costs a small amount per message.`)) return;

    setBusy(true);
    result.className = "notification-result";
    result.textContent = "";
    const bar = element("progress");
    const status = element("p", "Starting…", "muted");
    result.append(status, bar);
    try {
      let done = null;
      for await (const event of streamJson("notifications/generate", request())) {
        if (event.event === "error") throw new Error(event.detail);
        if (event.event === "progress") {
          bar.max = event.total || 1;
          bar.value = event.done;
          status.textContent = `Writing messages: ${event.done} of ${event.total}`;
        }
        if (event.event === "result") done = event;
      }
      await renderCampaignList();
      openCampaign(done.campaign.id);
    } catch (error) {
      result.textContent = error.message;
      result.className = "notification-result error";
    }
    setBusy(false);
  };
}

// --- Showing messages -------------------------------------------------------------------------

// One previewed message, with what the LLM knew about the user.
function messageCard(message, profile, channel) {
  const card = element("div", "", "card message-card");
  const facts = [
    `${profile.first_name} (${profile.user_id})`,
    `${profile.age}, ${profile.gender}, ${profile.city}`,
    profile.language,
    profile.profession,
    ...profile.health_issues,
    ...profile.goals.map((goal) => `goal: ${goal}`),
  ].filter(Boolean);
  card.append(element("p", facts.join(" · "), "muted"), element("p", message.message || "(no message was written)", "message"));
  const limit = { whatsapp: 400, sms: 160, push: 120 }[channel];
  const length = [...message.message].length; // [...text] counts letters, also in Devanagari
  card.append(element("p", `${length} characters`, length > limit ? "error small-text" : "muted small-text"));
  return card;
}

function messagesResult(messages, name) {
  const box = element("div");
  const csv = element("button", "Download CSV", "secondary small");
  csv.onclick = () => download(`${name.replace(/[^\w-]+/g, "_")}.csv`, toCsv(messages));
  box.append(element("div", "", "buttons"));
  box.firstChild.append(csv);
  box.append(rowsTable(messages.map((m) => ({ user_id: m.user_id, name: m.first_name, language: m.language, message: m.message }))));
  return box;
}

// Rows as CSV, the format spreadsheets and messaging services read. Quotes inside are doubled.
function toCsv(messages) {
  const quote = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const lines = [["user_id", "first_name", "language", "message"].join(",")];
  for (const m of messages) lines.push([m.user_id, m.first_name, m.language, m.message].map(quote).join(","));
  return "\uFEFF" + lines.join("\r\n"); // \uFEFF tells spreadsheet programs that the file is UTF-8
}

document.getElementById("new-campaign").onclick = newCampaign;
newCampaign();
