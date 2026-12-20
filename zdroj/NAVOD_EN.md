# Popisky – automatic photo captions with people recognition

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – bugs, ideas and questions go here (in the app: *Settings → About → Write e-mail*; the app version is added automatically).

Other languages: `NAVOD.md` (čeština), `NAVOD_SK.md` (slovensky), `NAVOD_HU.md` (magyar).

On your Mac the app finds people in photos (JPEG), recognises them by **face** or **jersey number** and fills their names into a prepared caption. Caption, names (IPTC *Person Shown*), keywords and other fields are written straight into the file, so Photo Mechanic sees them immediately.

**What stays with you and what is shared**

- Recognition runs on your Mac. **Photos and their captions are never sent anywhere.**
- If you turn on **sharing with colleagues**, the **people database** is sent to a private GitHub repository: names, group, party and role, small face crops, learned faces and club rosters. That way colleagues recognise the same people. You can exclude chosen people from sharing (chapter 10).
- The app also goes online for **updates** (it only downloads signed packages from GitHub).

---

## 1. Installation (once)

1. Unzip, e.g. into Documents. Don't move the `Popisky` folder afterwards (if you do, run the installation again).
2. Open **Terminal** (Spotlight → “Terminal”) and type `bash ` (with a space at the end).
3. Drag **Instalace.command** into the Terminal window and press Enter.
4. Installation takes a few minutes. It downloads Python, libraries and exiftool (verifying its checksum) and creates **Popisky.app**. The Terminal window closes itself at the end.

Then start Popisky.app with a double-click (no Terminal window) and drag it to the Dock. Requirements: macOS 12 or newer, internet during installation. A Mac with an M1 chip or newer is faster.

On first start a **guide** and an optional **tour** of the buttons appear. Start them any time with **?** at the bottom left. The guide asks for your details right away (name, copyright, source).

---

## 2. Window and controls

- The **window** first opens at about 90 % of the screen. When you resize or move it, the app remembers it.
- **Boxes** on every page can be **collapsed** (▾ at the top right of a box) or **dragged** elsewhere (handle ⋮⋮). The layout is remembered.
- **Language** at the bottom left: **CZ / SK / EN / HU**.
- **Appearance** – light ☀, system ◐ or dark ☾ – switch at the bottom left below the language.
- At the bottom left you see the app status and **☁️ Synced …** (when sharing is on – click to sync now).
- *Settings → App*: **Restart the app** and **Default settings** (restores recognition thresholds, display, window size and box layout; your details, database, captions and sharing stay).

---

## 3. Folders

```
Popisky/
├── Popisky.app          ← the app (created by the installation)
├── akce/                ← saved captions (text, name format, teams, photo fields)
├── databaze/
│   ├── tvare/           ← reference photos of people (Group/Name/photos.jpg)
│   ├── soupisky/        ← team rosters (Club.csv: number;name)
│   └── naucene/         ← what the app learned from your fixes (do not delete)
├── vstup/               ← default folder with photos to caption (you can pick another)
├── hotovo/              ← overview of each run (_prehled.csv), or copies of photos
├── Zálohy/              ← database backups
├── Ke smazání/          ← photos you marked for deletion in Review
├── export/              ← exports for Photo Mechanic and database files for sharing
├── program/             ← the program itself (replaced as a whole by updates)
└── nastaveni.txt        ← advanced settings (sensitivity)
```

Do not delete the hidden folders `.prostredi` (Python), `.nastroje` (exiftool) and `.aktualizace` (app state).

**Where it writes:** by default the app writes **straight into your JPEGs**, like Photo Mechanic – no copies. Only metadata change, not the image. If you switch off *Write straight into photos*, captioned copies are created in `hotovo/<caption name>/`.

---

## 4. Database: people, clubs, groups and parties

The **Database** section has tabs:

- **People:** *+ Add person* (name, group, club and jersey number, party, role and 3–10 face photos). Click a row to edit – rename, change group, or **transfer to another club**. Select several people to edit or delete them at once. When you add a person and a similar one already exists (no diacritics, reversed, typo), the app asks **“A similar person is already in the database”**. Above the table you see the **number of people** (mine / from colleagues) and a **Mine / From colleagues** filter. Click a column name to sort (e.g. by photos or size); **Size** shows how much disk space a person takes. *Edit selected* with one person opens their details; with several, it prefills what they have in common.
- **Photo with several people:** when an added photo contains several faces, the app shows them side by side and you click the one that belongs to the person. The other faces are cut off and covered in the database copy (your original photo is not changed). Photos already in the database with several faces have a yellow **2× face** label – click it to choose. After choosing, the app also offers the **other faces in the photo**: type a name to create another person (or add the photo to someone already in the database).
- **Clubs:** create, rename, delete, player roster, import/export of Photo Mechanic code replacements (chapter 9).
- **Photo Mechanic codes** can contain the whole text (`V31  goalkeeper Jan Novák`) – the program keeps the clean name and the role; codes without a number (coaches) are imported too. Caption format **as the Photo Mechanic code** (`<pm>`). Search by code (`V12`) in Database and Review. Names already written in the photo caption are used for unknown faces. In Review, **🩺 Add to diagnostics** attaches the current photo to diagnostics.
- **Merge:** clubs, groups and parties have a *Merge* button. Names differing only in case/diacritics are merged automatically; clubs sharing most players are offered for merging and a PM import merges into them.
- **Review:** click anywhere in the photo to add someone without a visible face; *Enter* = photo OK and next photo, *Esc* = back to the list; after the last person is assigned the next photo opens by itself; *Ignore everyone* for crowds.
- **Roster from match sheet** (sidebar): upload a photo or PDF of the match sheet; the program prepares Photo Mechanic codes (`K12⇥Jan Novák of Kladno`) and can add the rosters and a match caption. Favourite captions (☆), suggested person shows database photos, numbers after names.
- **Groups:** by default Politicians, Ice hockey, Football and Reportage (like the caption templates); add your own.
- **Parties:** created when you type a party at a person; can be renamed for everyone at once.
- **Sharing:** sharing with colleagues, backup, export and import (chapter 10).

Names are stored as **First Last** (“NOVÁK Jan” becomes “Jan Novák”). Deleted items go to `databaze/kos`, from where they can be restored. At the bottom: database size, *Shrink database* and *Empty bin*.

---

### App language and caption language

These are two separate settings. The **app language** (menus and buttons) is switched bottom left: CZ / SK / EN / HU. The **caption language** is in *Settings → My details*. You can have the app in Czech and write captions in English for an agency. A single caption can also have its own language (*Edit caption → Caption language*).

**People's roles are stored separately for each language in the shared database** (“předseda vlády” / “Czech Prime Minister”…). The caption uses the role in the caption's language. If it is missing, **nothing is inserted** and the photo is flagged for checking (“missing role (EN)”). Another language is never used. Syncing with colleagues fills in each language separately, so nothing gets overwritten.

When editing a person, open **Role in other languages and name form**. Fill in a name for a language only where it is written differently (e.g. Hungarian “Babiš Andrej”). The **Missing role (EN)** filter shows who has no role in your language. Roles from older versions got their language automatically; if one is wrong, select the people and use **Role entered in the wrong language – move** in *Edit selected*.

---

## 5. Edit caption

In the sidebar **Edit caption** (or on *Caption photos* the buttons *Edit* / *+ New caption*).

**Caption text** – write it as usual and insert placeholders:

- `<JMENA>` – names from left to right, e.g. “(from left) Jan Novák (ANO) and Eva Malá (ODS)”,
- `<DATUM>` – the date the photo was taken, in words (“8 December 2026”), correct for every photo of a multi-day event,
- `<MESTO>` – the city from the photo fields.

Example: `Modernisation of the Tatra Trucks plant, <DATUM>, <MESTO>. [[Pictured: <JMENA>.]]` Text in `[[ ]]` is left out when nobody is recognised.

**Headline:** a field at the top above the caption text; it may contain placeholders too. Written to XMP and IPTC like in Photo Mechanic. The caption text is the **Description / Caption** field.

**Placeholder style** – choose at the top right of the editor: `<JMENA>`, `%JMENA%`, `#JMENA#` or **Custom…** – pick a character before and after (e.g. `$JMENA$`, `«JMENA»`). The app understands all styles, so older captions keep working. (Don't use curly braces `{ }` – Photo Mechanic uses them.)

**Names:**

- **Name format:** name only; Jan Novák (party); Jan Novák (role / club); Jan Novák (club); role Jan Novák; Jan Novák (club, no. 17); **Jan Novák z HC Vítkovice Ridera** (“from club”); or **Custom** – write your own, e.g. `Mayor <jmeno> (<strana>)`. You can use `<jmeno>` (name), `<funkce>` (role), `<klub>` (club), `<strana>` (party), `<cislo>` (number). An empty field is left out together with the connecting word before it.
- **“(from left)” and the joining word “and”** – how the list of names starts and is joined.
- **Who to expect:** groups (Politicians, Hockey…) or everyone. Faces are still compared with **everyone** in the database: people from the caption's groups are written at a normal match, others (e.g. a politician at a football match) only at a very sure match, otherwise they are offered in Review.
- **Replace existing caption:** camera text or an old caption is replaced; a Photo Mechanic caption containing `<JMENA>` is only filled in.

**Jersey numbers (sport):** a switch in the Teams and jersey numbers card. Turn it on for hockey, football and other sports and add both teams; leave it off for politics, reportage and other events. The jersey colour decides when both teams have the same number: pick it from the list, click the **circle** (any shade), take it with the **💧 eyedropper** from a photo, or leave **Automatic** – the app learns it from players it recognises for sure.

**Photo fields** (as in Photo Mechanic): city, region, country, source, author, copyright, urgency, **keywords** and **Special Instructions**. Empty fields leave the photo unchanged. Empty author, copyright and source are taken from *My details*.

**Agency fields** (AP, EPA, Reuters…) are permanent in Photo fields, ordered like in Photo Mechanic: Creator's Job Title, Credit, Caption Writer, Title / Object Name, Job ID (Transmission Reference), Category, Supplemental Categories (comma-separated) and Country Code. They fill in from an agency template; unique IDs of a specific photo (AP Item Id etc.) are never copied. Date style **English AP** writes “Thursday, Dec. 10, 2026”, **English** “10 December 2026” (EPA).

**More fields:** if you use extra Photo Mechanic fields (Headline, Sublocation, Job ID, Credit…), add them with *+ Add field*. When you load a colleague's .XMP template (*Load caption from PM*), their extra fields appear automatically. Only IPTC/XMP text fields can be written.

**Date language:** top right of the editor – “8. prosince 2026”, “8 December 2026”, “2026. december 8.”… The default is the app language.

**Templates:** Politics, Hockey, Football and **Reportage** (everything else – name only or “Jan Novák from club”). Open a template, adjust it and save it under a new name. Templates are in the app language – after switching the language, unchanged templates are replaced by those in the new language.

**Favourite values:** for City, Region, Country and Source click ☆ – the value becomes a favourite and is offered first (recent values below). Picking a known city fills in region and country. A new caption takes region, country and source from favourites or the last caption.

**Unfinished caption:** the editor keeps what you type – even if you close the app. When you open the same caption (or a new one) again, the unfinished text is restored; *Discard changes* goes back to the saved version.

**My default caption** (*Settings → My details*): upload your Photo Mechanic template (.XMP) and every new caption is pre-filled in your style.

---

## 6. Caption photos

1. Choose the **Caption** and the **Photos** folder – click the folder path (or *Choose folder…*). Put photos there e.g. by exporting from Lightroom.
2. **Step 1 · Load and recognise:** the app loads the photos from the chosen folder and shows who is in them. **Nothing is written yet** (cards are marked NOT WRITTEN).
3. Fix anything in **Review** if needed (chapter 7).
4. **Step 2 · Write captions into photos:** writes caption, names and fields – including your fixes. You can skip step 1 and click here straight away.

Below the results a **what next** panel offers *Review*, *Write captions*, *🔎 Re-recognise* (after adding people) and *↻ Refresh*.

**Watch folder:** when it is on and the app is running, every new photo you save into the folder (e.g. a continuous Lightroom export during a long event) is **recognised and captioned automatically** within seconds – no action needed. Uncertain photos get the KONTROLA keyword.

**Also caption photos the app has captioned before:** normally they are skipped; switch on to create the captions again (e.g. after adding people).

How the app decides: sure face → name written; jersey number on the roster with a clear team → written; unsure face → not written, photo tagged **KONTROLA**; face and number disagree → the face wins and the photo is tagged KONTROLA. Names are ordered left to right; people in the background are ignored. Reasons are also in `hotovo/<caption>/_prehled.csv`.

---

## 7. Review

Photos the app was unsure about (red dot at **Review**):

1. Click a photo – frames around faces (green = recognised, orange = decide, dashed = background).
2. **Click a face** → “Who is it?”: *Yes, it is …*, *Find in database* (works without diacritics too), *New person*, *Ignore*, *Remove name*.
3. The photo is **fixed immediately** (for loaded photos the preview is fixed and written in step 2) and the face is remembered.
4. **Decide once, fixed everywhere:** the app immediately looks for that person in the other photos to review. Manually with *🔎 Re-recognise photos to review*.
5. **Unneeded photos:** ✕ on a card → *Move to “Ke smazání”* (you delete them yourself) or *Only remove from list*. The app never deletes a photo by itself.

---

## 8. Learning

The app learns from every decision in Review by itself. The **Learning** page also suggests what else it can learn – just go through it from the top:

1. **Who is it? – recurring unknown faces.** The app groups faces it saw in several photos but doesn't know. Type the name (it suggests people from the database) and click *Save* – the name is added to all those photos and the app recognises the person next time. A new person is created right away (it asks for the group). If you don't know, click *Don't know*.
2. **Corrected in Photo Mechanic.** If you changed names in PM after captioning, click *Find corrected photos* – you see what the app wrote and what you corrected. *Learn from these photos* remembers the corrections.
3. **People with few photos.** The app recognises them less well – *Add photos* opens the person; add 3–10 face photos.

At the top there is a summary: how many people the app knows, how many faces it learned, how many mistakes it remembers and how many photos wait in Review.

---

## 9. Photo Mechanic (import / export)

- **Template (.XMP):** *Edit caption → Save as PM template* creates `export/<caption>.XMP` (load it in PM via *Metadata Template → Load*). *Load caption from PM* takes caption, keywords and fields from your template or a captioned photo.
- **Code Replacements:** *Database → Clubs → Import from PM / Export for PM* (e.g. `=v17=` → Jan Novák). The **code character** (e.g. `/v17/`) is set there too.

---

## 10. Sharing with colleagues, backup

*Database → Sharing*

**What is shared:** the people database – names, group, party, role, face crops, learned faces, rosters. **Not shared:** photos and their captions.

**Automatically via private GitHub** (card Shared database with colleagues):

1. The repository is pre-filled (`kvbgcvh2dt-maker/popisky-databaze`, private).
2. **My name in sharing** – different for every colleague.
3. **Access token** (`github_pat_…`) – you get it from the administrator. Save and *Test connection*.

The app then syncs by itself: **at start**, **every 15 minutes** it downloads colleagues' news, **within a minute of your change** it uploads it and **on close** it uploads the last changes. When the app isn't running nothing syncs – it catches up at the next start. Sync immediately by clicking **☁️** at the bottom left.

Nothing is overwritten; databases complement each other. Renames, merges and deletions for everyone are done by **administrators** (chapter 11); others send proposals.

**Advanced – people I don't want to share:** people on this list are not sent to colleagues (not even their renames). What colleagues received earlier stays with them.

**As a file:** *Export database* creates a `.zip` (e-mail, AirDrop…) – choose groups and clubs, or **All** with one click; *Choose database file…* shows a preview, then *Merge*.

**Backup:** *Back up database* saves everything (faces, rosters, learning, captions, settings) to `Popisky/Zálohy`; the app also backs up once a day by itself (last 3 kept). *Restore from backup…* brings the state back – the current one is backed up first. Copy a backup to an external drive from time to time.

*How to create the access token (administrator):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (direct: github.com/settings/personal-access-tokens/new). *Repository access:* only `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Administration (administrators)

The **Administration** section in the sidebar (Database editing, Statistics) is hidden – only administrators see it.

- **Becoming an administrator:** *Settings → My role in the shared database*. The **main administrator** verifies once with *I am the main administrator – verify with key (.pem)* and the file `Popisky-soukromy-klic.pem` (the key is never stored or sent). A **colleague** clicks *Request administrator role* (sharing must be set up). Administrators see the request in *Database editing*; once any administrator approves it, the colleague's app offers a **restart** within a minute and the Administration section appears.
- A colleague **needs no extra key** – the same sharing access token as everyone else is enough. The app creates the administrator's signing key itself and stores it in the Keychain.
- **Removal:** in *Database editing → Administrators* any administrator can remove a deputy (*Remove*); the main administrator cannot be removed. Their further fixes are then rejected; earlier ones can be undone in *History of fixes*. If sharing were misused, create a new access token on GitHub and give it only to trusted colleagues.
- **Administrators' fixes** (rename, merge two people, delete a person or one face) are **applied for everyone**. Others send **proposals to approve**.
- **Possible duplicates:** the same person written differently; for people with photos the faces are compared too.
- **History of fixes:** who, what and when; an administrator can undo a fix.
- **Statistics:** at the top the current state – people in the shared and your database, sharing colleagues (and who is on an older version), photos to review, size on GitHub, last sync. Below usage per week / month / total, a chart of captioned photos, the shared database by group and a colleagues table. The last known state appears immediately; fresh data from GitHub load by themselves. Only numbers and database names are counted.
- **People in the shared database** (in Database editing): everyone colleagues share, who shares them, how many photos and whether the person is in your database too; with search and group filter.

Every fix is **digitally signed** with the administrator's key – a colleague without rights cannot forge it, even with access to GitHub.

---

<!-- jen-spravci -->
### Managing from your phone (iPhone)

You can review the shared database and fix it from your iPhone, without the App Store.

1. *Database editing → Manage from your phone → Link phone* shows a QR code.
2. On the iPhone point the Camera at it, open the link in Safari and tap *Share → Add to Home Screen*.
3. The phone shows **Overview**, **People** (search, details), **Review** (different spellings, similar or swapped names, letter case, different parties and roles between colleagues, missing roles) and **Corrections**.

Corrections from the phone (rename, merge, delete, group, party and roles) are sent as proposals. **Popisky on your Mac signs and distributes them at the next sync** – the administrator key never goes to the phone. *Unlink phone* revokes the link if you lose the phone.

*Once*, the owner of the `popisky` repository must enable GitHub Pages: *Settings → Pages → Deploy from a branch → main / docs → Save*.

<!-- /jen-spravci -->
---

### When something doesn't work – diagnostics

*Settings → Diagnostics for support → Create diagnostics* creates one `Popisky-diagnostika-….zip` file (shown in Finder) – send it to the developer. It contains the app and macOS versions, settings, captions, rosters, the error log and the last run; no access keys or tokens. You can also attach photos that ended with an error or without a found face (max. 10, downscaled).

---

## 12. Updates and models

*Settings → Updates*

- The app checks for new versions (every few hours, also while the app is running) and prepares them; they are applied at the next start, or right away with *Restart and finish*.
- Every update is **digitally signed** and checksum-verified, downloaded only over https.
- **Skipped versions are fine** – every update contains the whole program. After the start you see **what's new** in all skipped versions (history: *Settings → Guide → What's new*).
- If a new version fails to start, the launcher restores the previous one. Your data are never changed by updates.
- *Recognition models:* switching the face model – the app recalculates everything and you can switch back.
- **New models:** when a better recognition model comes out, it ships with an update (signed like the program). The app downloads it for everyone, recalculates learned faces from the stored crops and you'll see it in *What's new*. Nothing to do.

---

## 13. Settings

- **My details:** author, copyright and source (newsroom or agency) – added to every photo unless the caption says otherwise. **My default caption** from .XMP.
- **Write into photos**, **language**, **guide**, **what's new**, **Restart the app**, **Default settings**.
- **Disk space:** what takes how much and *Free up space* (deletes the previous app version, tool docs and old logs – never photos, the database or backups). The app also cleans up after every update. Most of the size is Python with libraries (~150 MB) and recognition models (~40 MB) – that's normal.
- **My role in the shared database** (administrator request).
- Advanced in `nastaveni.txt`: recognition sensitivity (`JISTA_SHODA`, `MOZNA_SHODA`), how long to keep records (`ZAZNAMY_DNU`) and more.

---

## 14. Privacy and security

**Your data:** face embeddings are biometric data. They are in the `databaze/` folder (accessible only to your macOS account) and – if you turn on sharing – in your colleagues' private repository. Delete a person in the app; an administrator deletes them for everyone.

**The app:**

- The window talks to the program only inside your Mac (127.0.0.1) and websites in a browser cannot reach it: a random secret key for every start, checks of address and origin, a strict page security policy. All interfaces are tested with malicious data.
- Updates and administrators' fixes are digitally signed; everything from the network goes over https with a verified certificate.
- Packages (database, backups, updates) are checked against dangerous paths, “zip bombs” and huge files. Only real JPEGs are processed (no links to other files).
- The sharing token and the administrator's signing key are kept in the **macOS Keychain**.
- The app never deletes photos by itself and never opens programs or scripts.

**What you should take care of:** never publish the private key `Popisky-soukromy-klic.pem` or the GitHub access token; give the token only to colleagues you trust, and if it leaks, delete it on GitHub and create a new one. The app is not signed with Apple (that requires a paid Apple Developer account), so the installation unblocks it – take the installer only from the administrator.

---

## 15. When something doesn't work

- Write to **info@lukaskabon.cz** (in the app *Settings → About → Write e-mail*).
- Attach `.aktualizace/aplikace.log` and `.aktualizace/spoustec.log` from the Popisky folder (show hidden files in Finder with ⌘⇧.).
- *Settings → App → Restart the app* often helps.
