# Heraldly

**Your words, delivered by voice.** Type a message, enter a phone number and pick a male or
female voice. Heraldly calls the number and an AI voice speaks the message. The person you
call only needs a phone. It suits birthday wishes, reminders and important updates.

Every call opens by saying that it is automated, that the voice is AI, and who sent the message.

> **Live calling is untested.** The Twilio code is covered by tests that replace Twilio with a
> stand-in. No real call has been placed with it yet.

## Run it locally

You need Python 3.12 or newer. No phone provider account is needed.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Open http://localhost:8000. There is no sign-in: anyone who can open the site can use it.

This starts in **practice mode**: calls are simulated, no phone rings, and both the page and
each saved call say so. The last four digits of the number choose the outcome:

| Number ends in | Simulated outcome |
| --- | --- |
| `0001` | Line busy |
| `0002` | No answer |
| `0003` | Failed |
| anything else | Completed |

For example, `+1 415 555 0001` is busy.

Run the tests with `python manage.py test`. They ignore `.env`, so they never use real credentials.

## The form

- **Phone number** is converted to international format. Set `HERALDLY_DEFAULT_REGION` (such as
  `IN` or `US`) to accept local numbers. It's blank by default, so numbers need a country code.
- **Voice** is male or female. The actual voices and the language are set in `.env`.
- **Message** can be up to 500 characters.
- **From** is the name spoken in the opening line. It was added because every call must say who
  sent it. Set `HERALDLY_DEFAULT_SENDER` to make the field optional.

## Go live with Twilio

You need to supply:

1. **A Twilio account.** A free trial only calls numbers you have verified, in your own country,
   and has 75 minutes ([trial guide](https://www.twilio.com/docs/usage/trials/try-out-voice)).
   To call anyone else, upgrade it, after reading point 6.
2. **A voice-capable Twilio number**, for `TWILIO_FROM_NUMBER`.
3. **The Account SID and an API key** (its SID and secret) from the Twilio Console. With the
   primary Auth Token as well, a hosted app gets status from Twilio instead of asking for it.
4. **Permission to call your destination countries**, turned on in the Console's voice
   geographic permissions.
5. **A public https address** for a hosted app, so that Twilio can report call status.
6. **A decision about open access.** Heraldly has no sign-in, so once live, anyone who finds the
   address can call strangers at your expense, limited only by the caps below. Real calls stay
   off until you set `HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=true`. Putting the site behind an access
   control, such as a password at your proxy, is much safer.

Then set these in the server's environment or `.env`:

```ini
DJANGO_DEBUG=false
DJANGO_SECRET_KEY='<a long random value>'
HERALDLY_PROVIDER=twilio
HERALDLY_ALLOWED_REGIONS=IN
HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=true
TWILIO_ACCOUNT_SID=<yours>
TWILIO_API_KEY_SID=<yours>
TWILIO_API_KEY_SECRET=<yours>
TWILIO_AUTH_TOKEN=<yours>
TWILIO_FROM_NUMBER=<your Twilio number>
PUBLIC_BASE_URL=https://your-domain.example
```

Check the setup, then start the server behind your https address:

```bash
python manage.py check
python manage.py migrate
gunicorn heraldly.wsgi
```

The app won't start in live mode if a credential is missing, debug is on, the public
address is set but isn't https, or open access hasn't been accepted. For the first test, call your own phone.

### Try a real call from your own computer

You don't need a server or a public address for a first call. Set the values above in `.env`,
but leave `PUBLIC_BASE_URL` blank: Heraldly then asks Twilio for the call's status. Run:

```bash
gunicorn heraldly.wsgi --bind 127.0.0.1:8020
```

Open http://localhost:8020. Only your computer can reach it.

## Deploy on Render

`render.yaml` runs Heraldly on Render's free plan with **real calls** through a Twilio **trial**
account. For practice mode, change `HERALDLY_PROVIDER` to `mock`. In the Render Dashboard,
choose **New > Blueprint** and pick this repo. Every commit to `main` is deployed.

On the free plan the app sleeps after 15 minutes without visitors, and the next visit takes a
while to load. **Sleeping or restarting erases the database**: past calls are lost.

Add these in the Environment tab: `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`,
`TWILIO_API_KEY_SECRET`, `TWILIO_FROM_NUMBER` and `HERALDLY_ALLOW_PUBLIC_LIVE_CALLS=true`.

**Before you upgrade the Twilio trial**, add access control and a lasting database. On a trial,
Twilio only calls numbers you have verified and there is nothing to bill. Once upgraded, anyone
could call any allowed number at your expense, and each restart resets the call limits. For a
lasting database, use a paid Render plan with a persistent disk, set `DJANGO_DB_PATH` to a file
on it (such as `/var/data/db.sqlite3`), and remove `HERALDLY_ALLOW_TEMPORARY_DATABASE`.

## Voices and languages

The voice language has to match the language people type in. The defaults are US English. For
Indian English, for example:

```ini
HERALDLY_VOICE_LANGUAGE=en-IN
HERALDLY_VOICE_MALE=Google.en-IN-Neural2-B
HERALDLY_VOICE_FEMALE=Google.en-IN-Neural2-A
```

The opening line is always in English; it lives in `calls/script.py`. See Twilio's
[voice list](https://www.twilio.com/docs/voice/twiml/say/text-speech) for other options.

## What the statuses mean

- **Completed** means the call was answered and has ended. Voicemail counts as an answer.
- **Unconfirmed** means the provider didn't reply clearly when asked to call. The call may still
  have gone out, so Heraldly never retries by itself. A later callback corrects the status.

## Consent and the law

Many countries restrict automated and AI-voice calls, and some require the person's consent
beforehand. The rules can also cover calling hours, do-not-call lists, caller ID and what the
call must say. You are responsible for following the rules where the people you call live. Only
call people who have agreed to it. The opening disclosure helps, but it doesn't replace consent.

If you plan to call **India**, read Twilio's
[India voice guidelines](https://www.twilio.com/en-us/guidelines/in/voice) first. Calls through
Twilio come from a non-Indian number, and calls without consent can be treated as spam.

This is general information, not legal advice.

## Protection against misuse

- Anyone can use the site, but real calls need an explicit go-ahead (see "Go live with Twilio").
- Calls are limited per visitor address per hour, per number per day, and in total per day. Failed attempts
  count too. The limits are set in `.env`.
- Premium-rate numbers are refused, and `HERALDLY_ALLOWED_REGIONS` limits the countries.
- Submitting the same form twice places one call.
- Status callbacks are accepted only with a valid Twilio signature.
- People see only the calls made from their own browser. Clearing cookies loses that access.
- Visitor addresses are stored only as a keyed hash. Behind a proxy, set
  `HERALDLY_CLIENT_IP_HEADER`, or all visitors share one hourly limit.

Also set a spending limit or usage alert in Twilio.

## Limitations

- On a Twilio trial, a custom message only works from a hosted app (with a public address),
  because trials accept only a link to the call instructions.
- Data is in SQLite, which suits one server. The file needs persistent storage. Phone numbers
  and messages are stored unencrypted and kept until you delete them.

## Use another provider

Subclass `CallProvider` in `calls/providers/base.py`, implement `place_call`, and implement
`parse_callback` (or `poll`) for status. Add the class to `PROVIDERS` in
`calls/providers/__init__.py`, then set `HERALDLY_PROVIDER` to its name.
