/**
 * ClearPath mail relay: lets the ClearPath API send email from your own Gmail.
 * Render's free plan blocks email ports, so ClearPath calls this script over HTTPS instead,
 * and Gmail sends the email from your address (about 100 emails a day on a normal Gmail account).
 *
 * Set up (once):
 *  1. Go to https://script.google.com, signed in with the Gmail you want to send from. Click "New project".
 *  2. Delete what's there, paste this whole file, and change SECRET below to a long random text.
 *  3. Click Deploy > New deployment > type "Web app". Execute as: Me. Who has access: Anyone. Deploy.
 *     Allow the permissions Google asks for (it needs "Send email as you").
 *  4. Copy the Web app URL (ends in /exec). In Render (clearpath-et-api > Environment) set
 *     MAIL_RELAY_URL = that URL and MAIL_RELAY_SECRET = the same SECRET as below.
 */
const SECRET = 'change-me-to-a-long-random-text';

function doPost(e) {
  let body;
  try {
    body = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply({ ok: false, error: 'not JSON' });
  }
  if (!SECRET || SECRET.indexOf('change-me') === 0 || body.secret !== SECRET) {
    return reply({ ok: false, error: 'wrong secret' });
  }
  if (!body.to || !body.subject) return reply({ ok: false, error: 'to and subject are needed' });
  MailApp.sendEmail({
    to: body.to,
    subject: body.subject,
    body: body.text || '',
    htmlBody: body.html || undefined,
    name: body.name || 'ClearPath',
  });
  return reply({ ok: true, left_today: MailApp.getRemainingDailyQuota() });
}

function reply(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}
