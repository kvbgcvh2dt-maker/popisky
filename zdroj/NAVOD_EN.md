# Popisky – automatic photo captions with people recognition

© 2026 Lukáš Kaboň · **info@lukaskabon.cz** – bugs, ideas and questions go here (in the app: *Settings → About → Write e-mail*; the app version is added automatically).

Other languages: `NAVOD.md` (čeština), `NAVOD_SK.md` (slovensky), `NAVOD_HU.md` (magyar).

On your Mac the app finds people in photos (JPEG), recognises them by **face** or **jersey number** and fills their names into a prepared caption. Caption, names (IPTC *Person Shown*), keywords and other fields are written straight into the file, so Photo Mechanic sees them immediately.

**What stays with you and what is shared**

- Recognition runs on your Mac. **Photos and their captions are never sent anywhere.**
- If you turn on **sharing with colleagues**, the **people database** is sent to a private GitHub repository: names, group, party and role, small face crops, learned faces and club rosters. That way colleagues recognise the same people. You can exclude chosen people from sharing (chapter 10).
- The app also goes online for **updates** (it only downloads signed packages from GitHub).

---

## What the app can do – overview

| What | Where | Chapter |
|---|---|---|
| Recognises people by **face**, athletes also by the **number and surname on the jersey** | automatically | 6 |
| Fills the caption with **names left to right**, date, city, role, party or club | Edit caption | 5 |
| Writes caption, names (*Person Shown*), keywords and agency fields **straight into the JPEG** – Photo Mechanic sees them at once | Caption photos | 6 |
| **Watches a folder** – photos exported during the shoot are captioned by themselves | Caption photos | 6 |
| **Review** of uncertain photos: click a face, click in the photo (person from behind), keys Enter / Esc / → | Review | 7 |
| **New person straight from the photo** – type the name, Enter; in Database they stay orange *NEW* until you complete them | Review, Database | 7, 4 |
| **Learns** from every fix, offers recurring unknown faces and corrections made in Photo Mechanic | Learning | 8 |
| Database of people, **sports** (team and individual), clubs & teams, groups and parties; **merging** duplicates | Database | 4 |
| Photo Mechanic **Code Replacements** – import, export, names in the caption exactly as in your codes | Database → Clubs & teams | 9 |
| **Roster from match sheet** – prepares codes and rosters from a photo or PDF of the match sheet | Roster from match sheet | 9 |
| **Sharing the database** with colleagues via private GitHub, backups | Database → Sharing | 10 |
| Administrators: fixes for everyone, statistics, management from an iPhone | Administration | 11 |
| **Report a problem** to the administrator in one click (with diagnostics), **automatic updates** | Settings | 11, 12 |
| Four app languages (CZ / SK / EN / HU) and a separate caption language | bottom left, Settings | 2, 4 |

**Quickest start:** go through the guide (it opens by itself, otherwise **?** at the bottom left) → in *Edit caption* pick a template and save the caption → in *Caption photos* choose the folder and click *Load and recognise* → in *Review* fill in whoever the app didn't recognise → *Write captions into photos*.

---

## 1. Installation (once)

1. Unzip, e.g. into Documents. Don't move the `Popisky` folder afterwards (if you do, run the installation again).
2. Open **Terminal** (Spotlight → “Terminal”) and type `bash ` (with a space at the end).
3. Drag **Instalace.command** into the Terminal window and press Enter.
4. Installation takes a few minutes. It downloads Python, libraries and exiftool (verifying its checksum) and creates **Popisky.app**. The Terminal window closes itself at the end.

Then start Popisky.app with a double-click (no Terminal window) and drag it to the Dock. Requirements: macOS 12 or newer, internet during installation. A Mac with an M1 chip or newer is faster.

On first start the **guide** appears: what the app can do, your details (name, copyright, source), database, captions, sport and rosters, captioning, Review and sharing. At the end you can start a **tour** that shows the buttons right in the app (arrows → / ← forward and back, Esc to finish). Start both any time with **?** at the bottom left or *Settings → Guide*.

---

## 2. Window and controls

- The **window** first opens at about 90 % of the screen. When you resize or move it, the app remembers it.
- **Boxes** on every page can be **collapsed** (▾ at the top right of a box) or **dragged** elsewhere (handle ⋮⋮). The layout is remembered.
- **Language** at the bottom left: **CZ / SK / EN / HU**.
- **Appearance** – light ☀, system ◐ or dark ☾ – switch at the bottom left below the language.
- At the bottom left you see the app status and the sharing status (when sharing is on): while syncing, **⟳ Syncing…** spins, when done a green **✓ Synced just now** appears, then **Synced … ago**. Click to sync now.
- **Dots in the sidebar:** at *Review* = photos waiting for review, at *Database* = new people to complete, at *Settings* = an update is ready.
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

## 4. Database: people, sports, clubs, groups and parties

**People** are shown as a **face gallery**: card with photo, role, club, jersey number and size; a label shows the number of photos, “learned” or orange **no photo**. The left panel has quick filters (*Everyone, Without photo, From colleagues, Mine, Newly added*), **groups and sports** with counts and **the database size** (*Shrink database*). A warning “N people have no face photo” offers *Show them*. Click a card to open the person; tick the corner to select several. **Grid / Table** switches back to the full table (remembered).

**Clubs and teams** are cards: colour stripe, players and size, face thumbnails, a **Recognises by face X of Y** bar, sport, PM abbreviation with the resulting code, *Players* and *Export for PM*. Rename, merge and delete are under **⋯**.

**How it fits together**

- Everyone belongs to one **group**. A group is either a **sport** (Ice hockey, Tennis…) or another group (Politicians, Reportage). From the groups a caption knows whom to expect in the photos.
- A **team sport** (hockey, football, volleyball, para hockey) has **clubs & teams** with a roster: jersey numbers, Photo Mechanic codes. A player has a club and a number.
- An **individual sport** (tennis, athletics, swimming) needs nothing else – a name and photos are enough. You can fill in a club, no number is needed.
- Every club belongs to **one sport**. When you choose a club for a person, the group (sport) is filled in automatically.

| Sport | Type | Club | Jersey number |
|---|---|---|---|
| Ice hockey, Football, Volleyball, Para ice hockey | team | yes, with roster | yes |
| Tennis, Athletics, Swimming | individual | optional | not needed |
| Politicians, Reportage | other | – | – |

The **Database** section has tabs:

- **People:** *+ Add person* (name, group, club and jersey number, party, role and 3–10 face photos). Click a row to edit – rename, change group, or **transfer to another club**. Select several people to edit or delete them at once. When you add a person and a similar one already exists (no diacritics, reversed, typo), the app asks **“A similar person is already in the database”**. Above the table you see the **number of people** (mine / from colleagues) and a **Mine / From colleagues** filter. The table scrolls on its own and the header stays on top; a large database shows 200 rows at a time (*Show more*), but search and *Select all* work on the whole database. Click a column name to sort (e.g. by photos or size); **Size** shows how much disk space a person takes. *Edit selected* with one person opens their details; with several, it prefills what they have in common; after a bulk edit clear the selection with **Done ✓**. **✕ Clear filters** resets the filters in one click. You can search by name and by the Photo Mechanic code (`V12`).
  - **Which photos it learns from:** the person window shows *Face photos* (base photos added by you or Review) and below them **Learned from captioned photos** – small face crops the program saved itself from finished photos (green) and mistakes it won't repeat (red, *not this person*). It compares against all of them. Crops are stored separately (`databaze/naucene`), which is why there are more than base photos. If it learned someone else, hover the crop and ✕ forgets it.
  - The same person in two groups (older versions or sharing) is merged into one folder at start-up – the photo count in Database then matches the person window.
- **New people to complete:** someone you add in Review appears **at the top in orange marked NEW · complete** (hover to see when, for which caption and in which photo they were created). Above the table there is a line with the number of new people, *Show only new* and *All are fine*; the filter has *Newly added*. Click the row, fill in club, number or role and save – the mark disappears. If there is nothing to add, just click **✓** next to the name. The mark is only on your Mac, it is not shared.
- **Player transfer (2.8.4):** in the player's window use *Transfer…* next to the Club field; for several players select them in the list and use *Transfer…* in the bottom bar. Choose the new club; the number is pre-filled – if someone in the new club already has it, you see it at once together with the nearest free numbers (empty = no number, e.g. a coach). Next to it you see the new Photo Mechanic code (=V49= → =H9=). After *Transfer* the bottom bar offers *Undo* (also restores the old number). The player leaves the old club's roster, the PM code changes, the transfer reaches your colleagues; if the new club plays another sport, the player moves to that sport's group too.
- **Photo Mechanic codes (2.8.4):** a player's code is always the club letter(s) plus the roster number. A new number (in the window, by transfer, from a 34_First_Last.jpg file name, from a colleague), a corrected name or a new club abbreviation reach the Export for PM and the files in *export/Code replacements* at once – coaches included (VVT → VITT). Importing a PM CR file into an existing club adds players and deletes nothing; names without accents are matched with those already in the database, and the club's abbreviation is kept. **(2.8.5)** Each event team has a **CR** field with the club letter – change it right there; it applies to the club everywhere (all events, PM files, colleagues). Letters only (max 6); an empty field removes it. The **Assign unique letters…** button (Database → Clubs & teams) proposes one letter per club, unique within its sport; letters you type are kept and the rest is recalculated.
- **Photo with several people:** when an added photo contains several faces, the app shows them side by side. Click the one that belongs to the person (green – *Keep*, the others red – *Will be removed*) and confirm with **Keep the chosen face**. If the whole photo is wrong, **Delete the whole photo**. For a saved photo, open the choice with the yellow *2× faces* label; ✕ and *Delete the whole photo* delete straight away (to the database bin). The other faces are cut off and covered in the database copy (your original photo is not changed). Photos already in the database with several faces have a yellow **2× face** label – click it to choose. Such photos are not shrunk. After choosing, the app also offers the **other faces in the photo**: type a name to create another person (or add the photo to someone already in the database). Without a name the face is not used.
- **Clubs & teams:** *+ New club / team* (name and sport), rename, delete, player roster, import/export of Photo Mechanic code replacements (chapter 9). In the **Sport** column choose which sport the club belongs to; the list can be filtered by sport. If a club has no sport, the app guesses it from the players and shows it as *Ice hockey – guess*. Confirm it with **✓** next to it, by choosing a sport, or all at once with *Confirm all guesses*.
- **Merge:** clubs, groups and parties have a *Merge* button – choose what to join it with and which name stays. Nothing is deleted: players are joined into one roster (with the same number, the club that stays wins), groups also join photos of the same person. Names differing only in case or diacritics (“HC Vitkovice ridera” and “HC Vítkovice Ridera”) are merged automatically at start. When two clubs share most players, the app offers to merge them and a Photo Mechanic import merges into them directly.
- **Groups & sports:** by default the sports Ice hockey, Football, Volleyball, Para ice hockey (team), Tennis, Athletics, Swimming (individual) and the groups Politicians and Reportage. Add another sport or group with *+ New group / sport* and choose *Team sport*, *Individual sport* or *Other* in the **Type** column. Delete what you don't need (people are moved elsewhere).
- **Parties:** created when you type a party at a person; can be renamed for everyone at once.
- **Sharing:** sharing with colleagues, backup, export and import (chapter 10).

Names are stored as **First name Surname** (e.g. “NOVÁK Jan” becomes “Jan Novák”). Deleted items go to `databaze/kos`, from where they can be restored. At the bottom you see the database size, *Shrink database* and *Empty bin*.

---

### App language and caption language

These are two different settings. The **app language** (menus and buttons) is at the bottom left: CZ / SK / EN / HU. The **caption language** is in *Settings → My details*. So you can run the app in Czech and write captions in English for an agency. A single caption can have its own language too (*Edit caption → Caption language*), e.g. the newspaper in Czech and AP in English.

**People's roles are stored separately for each language in the shared database** (“předseda vlády” / “Czech Prime Minister” / “predseda vlády” / “miniszterelnök”). The caption uses the role in the caption's language. If it is missing, **nothing is inserted** and the photo is flagged for checking (“missing role (EN)”). Another language is never used. Syncing with colleagues fills in each language separately, so your Czech role is not overwritten by a colleague's English one and vice versa.

When editing a person, open **Role in other languages and name form** below the role. Fill in a name for a language only where it is written differently (e.g. Hungarian “Babiš Andrej”). The **Missing role (EN)** filter shows who has no role in your language. Roles from older versions got their language automatically; if one is in the wrong language, select the people and use **Role entered in the wrong language – move** in *Edit selected*.

**Photos by file names and new players (2.8.2):** in the Database, *Add photos by file names* (or the ⋯ menu of a club) matches photos named after people (viktor_budinsky.jpg, also without accents or surname_first-name) and saves them as face photos. People who are not in the database are shown with a pre-filled name and added straight to the team selected at the top. A number at the start of the name becomes the jersey number (23_matous_babka.jpg). Click a name to correct it; *check name* means the file name had no accents. The same photo is never added twice – not even resized or received from a colleague. Right after saving, the bar at the bottom offers *Undo*.

**Jersey numbers and photo export (2.8.3):** a number at the start of the name (34_First_Last.jpg) also sets the number of players already in the database – added automatically when they have none, changed only when you tick *change to #…*, never taken from another player of the club. It then appears in the *Export for PM*. A club's ⋯ menu has *Export face photos*: each person's title photo is saved to *export/Fotky tváří/<club>* as 34_First_Last.jpg (without a number First_Last.jpg). The folder can be imported again without duplicates.

---

## 5. Edit caption

In the sidebar **Edit caption** (or *Edit* / *+ New caption* on the *Caption photos* page).

Write the **caption text** as usual and insert placeholders:

- `<JMENA>` – names left to right, e.g. “(from left) Jan Novák (ANO) and Eva Malá (ODS)”,
- `<DATUM>` – the date the photo was taken, in words (“8 December 2026”); for multi-day events the right date for each photo,
- `<MESTO>` – the city from the photo fields.

Example: `Modernisation of the Tatra Trucks plant, <DATUM>, <MESTO>. [[Pictured <JMENA>.]]` → “Modernisation of the Tatra Trucks plant, 8 December 2026, Kopřivnice. Pictured (from left) Jan Novák (ANO).” Text in `[[ ]]` is left out when the app recognises nobody in the photo.

**Headline:** the field above the caption text; it can contain placeholders too (e.g. “President's visit, <MESTO>”). It is written to XMP and IPTC like in Photo Mechanic. The caption text is the **Description / Caption** field.

**Placeholder style** at the top right of the editor: `<JMENA>`, `%JMENA%`, `#JMENA#` or **Custom…** – choose the character before and after (e.g. `$JMENA$`, `«JMENA»`). The app understands all styles, so older captions keep working. (Don't use curly braces `{ }` – Photo Mechanic uses them.)

**Names:**

- **Name format** – pick a tile with a live example, grouped by event type: *Sport:* **Photo Mechanic code** (recommended), **Name from club** (“Jan Novák from HC Vítkovice Ridera” – in Czech “z”), Name (club, č. number), Name (club), Name (club, no. number). *Politics and public events:* **Role name (party)** (recommended), Name (party), Role name, Name (role). *Other:* Name only, **Custom** – built from tags *Name, Role, Club, Number, Party, Code* and your own text; an unknown tag is flagged by the check.
- **Joining several names:** *At the start* (“(from left)” – only with several names) and *Before the last name* (“and”); commas between the others. A rule with examples for 1, 2 and 3 names is shown; the preview uses your teams and switches *1 / 2 / 3 / Nobody*.
- **“(from left)” and the word “and”** – how the list of names starts and is joined. The app never changes letter case – “(from left)” stays lower case, “(From left)” upper case, even at the start of a sentence.
- **Who the app expects:** groups (Politicians, Ice hockey…) or everyone. Faces are still compared with **everyone** in the database: people from the caption's groups are written on a normal match, others (e.g. a politician at a football match) only on a very sure match, otherwise they are offered in Review.
- **Overwrite the existing caption:** camera text or an old caption is replaced; a Photo Mechanic caption with the `<JMENA>` placeholder is only completed.

**Jersey numbers (sport):** a switch in the Teams and jersey numbers card. For team sports (hockey, football, volleyball, para hockey) turn it on and add both teams; for individual sports, politics, reportage and other events leave it off. The jersey colour decides when both teams have the same number: pick it from the list, click the **circle** (any shade), take it with the **eyedropper** from a photo, or leave **Automatic** – the app learns it from players it recognises for sure. A match always has at most two teams – once both are chosen, *Add team* disappears (2.8.6).

**Full stop at the end:** when the caption ends with names, you don't need to type the full stop – the app adds it. If you type it and nobody is recognised, there won't be two.

**Editor layout:** at the top are the caption name, its status (*Ready* / *To fill in: N* – click to open what is missing), **Load caption from PM** and *Save caption*; this bar stays visible when scrolling. Below it are **My templates**. The form has five sections – one is open at a time, the others show a one-line summary and a green tick or an orange exclamation mark:
- **Caption and keywords** – what changes at every shoot: Description/Caption, keywords, Headline and Title. Placeholders show as coloured tags (*Names*, *Date*, *City*), inserted at the cursor with the buttons below. The part left out when nobody is recognised has a dashed frame – select text and click *Optional part*. To type placeholders by hand, switch to *Edit as text*.
- **Names** – name format, “(from left)”, conjunction, replacing the old caption.
- **Whom to look for** – groups and jersey numbers with teams.
- **Photo details** – creator and rights, location.
- **Advanced** – rare fields, placeholder style, caption language, saving a PM template.

On the right is the **Caption preview**: a picture with recognised faces, the finished caption, the main photo details and a check. The *2 recognised / Nobody* switch also shows the caption when nobody is recognised. Click anything in the preview to open the section where it is edited.

**My templates:** save your standard caption (creator, rights, location, names, whom to look for…) with *+ Save as template* – next time apply it with one click on its name and fill in just the caption and keywords. The template marked with a star (*Default for new captions*) is used for every *+ New caption*. *Manage* = change the default or delete. Templates stay on your computer and are not shared.

**Rename or delete a caption (2.9.2):** *Caption photos → Manage*. Photos are not touched, and photos waiting in Review stay with the renamed caption. A deleted caption is listed at the bottom under *Deleted*, where *Undo* restores it. If you change the name directly in *Edit caption*, the app asks whether to save it as a new one or rename the original.

**Caption categories (2.9.3):** the list in *Caption photos* and at the top of *Edit caption* is split into *Favourites*, *My captions* and *Samples*; click a category name to open or close it. Every caption has *Delete*, and in Samples you can *Delete all samples* at once. Deleted ones are listed under *Deleted*, where *Undo* restores them. When you edit and save a sample, the app offers *Save as mine*: the caption gets its own name and the sample stays as it was. A sample you change directly moves to My captions.

**Photo fields** (like in Photo Mechanic): city, region, country, source, author, copyright, urgency, **keywords** and **Special Instructions** (notes for the newsroom). Empty fields stay unchanged in the photo. Empty author, copyright and source are taken from *My details*.

**Agency fields** (AP, EPA, Reuters…) are fixed in the photo fields and ordered like in Photo Mechanic: Creator's Job Title, Credit, Caption Writer, Title / Object Name, Job ID (Transmission Reference), Category, Supplemental Categories (comma-separated) and Country Code. Loading an agency template fills them in; unique IDs of a particular photo (AP Item Id etc.) are never taken over. Date style **English AP** writes “Thursday, Dec. 10, 2026”, **English** “10 December 2026” (EPA).

**More fields:** if you use more fields in Photo Mechanic (Headline, Sublocation, Job ID, Credit…), add them with *+ Add field*. When you load a colleague's .XMP template (*Load caption from PM*), their extra fields are added automatically. Only text IPTC/XMP fields can be written.

**Date language:** in *More fields and advanced* (*Caption language*) – “8. prosince 2026”, “8 December 2026”, “2026. december 8.”… The default is the app language.

**Templates:** Politics, **Reportage** (everything else), Ice hockey, Football, Volleyball, Para ice hockey (with jersey numbers), Tennis, Athletics and Swimming (name and the club in brackets if the person has one). Open a template, edit it and save it under a new name. Templates are in the app language – after switching the language, unchanged templates are replaced by templates in the new language.

**Favourite values:** for City, Region, Country and Source click ☆ – the value becomes a favourite and is offered first (recently used values below). Picking a city you already know fills in region and country. A new caption takes region, country and source from favourites or from the last caption.

**Unfinished caption:** the editor keeps remembering what you type – even if you close the app. Next time you open the same caption (or a new one), the unfinished text is restored; *Discard changes* returns the saved state.

**My default caption** (*Settings → My details*): upload your Photo Mechanic template (.XMP) and every new caption is prefilled the way you are used to.

---

## 6. Caption photos

1. Choose the **Caption** and the **Photos** – click the folder path (or *Choose folder…*). Put photos there e.g. by exporting from Lightroom.
2. **Step 1 · Load and recognise:** the app loads the photos from the chosen folder and shows who is in them. **Nothing is written into the photos yet** (cards are labelled NOT WRITTEN).
3. Fix anything in **Review** if needed (chapter 7).
4. **Step 2 · Write captions into photos:** writes the caption, names and fields – including your fixes. You can skip step 1 and click here straight away.

Below the results there is a **what next** panel: *Review*, *Write captions*, *Recognise again* (when you have added people meanwhile), *↻ Refresh*.

**More options** (collapsed part of the Photos card): *Watch folder*, *Caption photos the app has already captioned* and *Crowd*. When any of them is on, it shows next to the collapsed heading (“on: …”). Finished steps *Caption* and *Photos* get a green tick; after loading, the *what next* panel has a single main button that fits the situation.

**Watch folder:** when it is on and the app is running, every new photo you save into the folder (e.g. a continuous Lightroom export during a long event) is **recognised and captioned by itself** within a few seconds – no action needed. Uncertain photos get the CHECK label.

**Caption photos the app has already captioned:** normally they are skipped; turn this on to create the captions again (e.g. after adding people to the database). **Load and recognise** skips them too – corrections you made in Review are never lost. When a run finds new photos of people in the database (e.g. from Review), it learns them and the progress row shows **how many people it newly learned** (hover for names).

**Loading again is fast:** photos already captioned and unchanged since are recognised by name, size and modification time and are not opened at all. The next photo is always read from disk in the background while the previous one is being recognised.

How the app decides: sure face → the name is written; jersey number on a roster with a clear team → written; unsure face → not written and the photo gets **CHECK**; face and number disagree → the name follows the number and the photo gets CHECK. Names are ordered left to right, people in the background are ignored. Reasons are also in `hotovo/<caption>/_prehled.csv`.

- **Favourite captions:** the ☆ star next to the caption choice – favourites are at the top of the list.
- **Photo folder** after start is the last one used, otherwise the Desktop; the folder picker opens there.
- **Blurred people in the background (2.9.1):** at matches, an out-of-focus unknown face next to a sharp recognised player (a spectator behind the glass) is no longer reported and does not send the photo to Review. You can still click it in Review. Theatre, politics and other events without teams are unchanged.
- **Photo series (2.9.1):** when the app does not recognise a person in one photo but does in a photo taken within 2 seconds, it fills in the name (*photo series*) or only suggests it. It never learns from these names.
- **Face against number (2.9.1):** when the jersey number points to one player and the face to another, the name follows the number, but the photo goes to Review.
- **Pre-match check (2.9.1, optional):** for a caption with teams, the *Pre-match check* button lists players on the rosters with fewer than 4 face photos. Click to add photos.
- **Crowd:** a photo with at least as many people as set in *Crowd: from … people in the photo* (default 20, 0 = off) is processed quickly: no jersey reading (fans in jerseys don't get players' names), unknown people are not reported and the photo doesn't go to Review. Only a prominent person in the foreground the app recognises for sure gets a name. Its card has a grey **CROWD** label; find it in Review under *Crowd* and edit it if you like. Exception: when one face in the foreground is much larger (a player or speaker in front of full stands), it is a normal photo – jersey numbers are read and people in the background are ignored.
- **Cancel loading:** after *Load and recognise* there is a *✕ Cancel – write nothing* button. It discards the loaded results (they also disappear from Review) and nothing is written into the photos. People you identified in Review meanwhile stay in the database.

---

- **Photo in the overview (2.5.0):** in the person window hover a face photo or a learned crop and click **★** – it shows on the gallery card. A person with no face photo shows a learned face. Deleting a learned crop updates the “learned” count and recognition straight away.

## 7. Review

**Most useful photo first (2.9.1):** photos with an unknown person who is waiting elsewhere too come first. They show on how many more photos naming that person will help.

**Swipe back (2.7.6):** the swipe back / forward gesture on a Magic Mouse or trackpad (or ⌘[ and ⌘]) works as in Safari – between pages and from an open photo in Review back to the list.


Photos the app wasn't sure about (red dot at **Review**). At the top switch **To review / OK / Crowd / All** (with counts) – so you can check and fix photos the app captioned by itself too; *Next* then goes through the photos in order. Click a photo – you see frames around people: **green** = recognised, **orange** = you decide, **dashed** = background.

**Say who it is**

1. **Click a face** → “Who is it?” window: *Yes, it's …*, search the database (works without diacritics and by code `V12`), *New person*. The top shows what the app identified. Two different buttons:
   - **That's not X** (the app was wrong – it won't mix them up again): the app made a mistake. The name goes and the app remembers this face is not X. Then click again and pick the right person.
   - **Person in the background** (identified correctly, just not for the caption): identified correctly, just not for the caption (background). Nothing is forgotten.
   On the right is the list of people left to right; the legend under the photo explains the frame colours (green identified, orange decide, grey background / ignored).
2. The **suggested person** shows previews of their database photos under the button – you see at once whether it fits. Players have their Photo Mechanic code after the name, e.g. *Dominik Hrachovina (V49)* (without a code, the jersey number).
3. The photo is **fixed right away** (for loaded photos the preview; the file is written in step 2) and the app remembers the face.
4. **Decide once, fixed everywhere:** the app immediately looks for that person in the other photos to review. Meanwhile a floating label *Checking other photos…* shows at the bottom right (the window doesn't move). Manually: *Recognise photos to review again*. It also goes through photos where you already identified or ignored someone (the remaining faces), and every photo is compared again with everything learned so far when you open it.

**New person straight from the photo**

- In the “Who is it?” window type the full name. If the database doesn't know it, the first row is **Add new person “…”** – Enter (or a click) saves them together with the face photo.
- They get the **group from the caption** right away (*Ice hockey* for a hockey match, *Politicians* for a politics caption).
- In Database they then stay **at the top in orange marked NEW · complete** until you add club, number or role (chapter 4).
- *New person* opens the detailed form (group, club and number right away).

**More options**

- **Person without a face** (from behind, covered): click in the photo where they are – you add them like a face and the name is written into the caption in the right place from left to right.
- **Audience, fans:** *Ignore everyone in the photo* in one click.
- **Lying / falling player:** the program also looks for the jersey number next to the head and suggests the player in Review.
- **Helmet, side view:** write the name – it goes into the caption, but the program doesn't learn from such a face (otherwise every helmet from the side would become this player). *Just write the name* in *Who is this?* is then ticked.
- **Many crowd photos at once:** in the Review list drag the mouse across photos (like in Finder) or ⌘-click them. A *Selected* bar appears at the bottom – **Mark as crowd** ignores unknown people and moves the photos to *Crowd*; names recognised with certainty stay. Esc clears the selection. Removing and marking show in the list at once; writing to the photos runs in the background with progress at bottom right. To remove everything from Review, switch to *All* and click *Remove shown from review*.
- **How many are left:** next to *Back to list* you see “12 of 40 photos left to review” with a progress bar (in OK / All mode the photo's position). It drops right after every fix.
- **Photo is fine** is always at the top of the right column, in the same place whether there is one person in the photo or fifty.
- **Remove from Review:** ✕ on the card (or *Remove shown from review*) → the main button **Remove from Review** only takes the photos off the list – they stay in their folder and nothing happens to them. Only for photos you really don't want there is a discreet option on the left, *Move the photos out of the folder…* – it moves the originals to *Popisky/Ke smazání* and always asks once more. The app never deletes a photo itself.
- **Add to diagnostics** (top right) attaches this photo to the diagnostics for the developer.

**Quickly from the keyboard**

| Key | What it does |
|---|---|
| Enter | Photo is fine and the next one opens (in the “Who is it?” window it picks the first row) |
| Esc | Back to the photo list (or closes the “Who is it?” window) |
| → | Next photo |
| ← | Previous photo – even one you have already confirmed; you can correct it again |

When you identify the last person in a photo, the photo **stays open** – you can still fix another name or the keywords. Move on with Enter or *Photo is fine* (the button briefly flashes).

**What is saved automatically**

- As soon as you choose a person for a face (even a roster player without a photo yet), their face is saved to the database and the app recognises them next time.
- **Name colours in results:** green = by face, by hand or from the caption; blue = by jersey number. When you approve a photo (*Photo is fine*), faces recognised by number or caption are saved to the people in the database, so next time the app recognises them by face too.

- **The same photos again:** when you caption photos that already went through Review again (a copy in another folder, renamed, with a caption edited in PM, even a re-saved export), all your decisions still apply. A correction in Review is written to all copies of the photo.

---

## 8. Learning

**How the program learns (2.9.3).** The card at the top of Learning shows how many faces it recognised on its own in the last 4 weeks, how many it learned each week, where it knows faces from (your decisions in Review, by itself from very certain matches, corrections in Photo Mechanic, photos you added, colleagues), how well it knows people and whom it learned most recently. Click a face to open the person. The percentage also depends on whom you photograph: it is lower with new people.

The app learns from every decision in Review. The **Learning** page also suggests what else it can learn – just go through it from the top:

1. **Who is it? – recurring unknown faces.** The app groups faces it has seen in several photos but doesn't know. Type a name (it suggests people from the database) and click *Save* – the name is added to all those photos and next time the app recognises the person itself. A new person is created right away (it asks for the group). If you don't know, click *Don't know* and the group disappears.
2. **Corrected in Photo Mechanic.** If you changed names in PM after captioning, click *Find corrected photos* – you see what the app wrote and what you corrected. *Learn from these photos* remembers the corrections.
3. **People with few photos.** The app recognises them less reliably. Each shows club, number, party or role and code; the list is paged. *Add photos* opens the person – add 3–10 face photos.
4. **Who the program mixes up (2.9.1).** Built from your name corrections: who was mistaken for whom, how often and which stored face most likely caused it. If it does not show the right person, open the person and delete that face.
5. **What the program learned by itself (2.9.1).** After captioning, the app remembers new looks of people it recognised beyond doubt (high similarity with a margin, or face and jersey number agree). They stay on this computer only and are not sent to colleagues. If one is wrong, click it and the app forgets it; if you correct the name in Review, it disappears by itself. Switch it off with *Learn by itself from very certain matches*.

At the top you see a summary: how many people the app knows, how many faces it has learned, how many mistakes it remembers and how many photos wait in Review.

---

## 9. Photo Mechanic (import / export)

- **Template (.XMP):** *Edit caption → Save as PM template* creates `export/<caption>.XMP` (load it in PM via *Metadata Template → Load*). *Load caption from PM* takes over caption, keywords and fields from your template or a captioned photo.
- **Code Replacements:** *Database → Clubs & teams → Import from PM / Export for PM* (e.g. `=v17=` → Jan Novák). Set the **code character** (e.g. `/v17/`) there too.
  - The code text can be complete, as you write it in captions: `V31  goalkeeper Jan Novák of the Home team`. The app takes the clean name (Jan Novák) and role (goalkeeper) and remembers the whole text. Codes without a number (`VT  coach …`, `V  player without number`) are imported too. A club with the same name (even without diacritics) is joined with the one you already have.
  - Want names in the caption exactly as in your codes? Choose the name format **as the Photo Mechanic code** (placeholder `<pm>`). The `<kod>` placeholder writes the code itself.
  - In Database and when choosing a person in Review you can search by code – type `V12`.
- **Names already in the photo caption:** when you write a name in the caption in Photo Mechanic (e.g. with a code), the app uses it – it assigns it to an unknown face (several people left to right) and leaves the name in the caption. A person it knows by face is not assigned to a face that doesn't resemble them.
- **Numbers and names on jerseys:** the app reads the number even in a close-up where only the face is visible, and recognises the surname on the back of the jersey. A figure without a face (a spectator behind glass, a reflection) is no longer reported as an unknown person.

### Roster from match sheet

The **Roster from match sheet** item in the sidebar. Handy when a team comes to the match that you don't have in the database yet.

1. **Upload a photo of the match sheet** from your phone (JPEG, HEIC) **or a PDF** (hockey, football…). The app reads both teams, numbers, names and coaches, date, competition and venue.
2. Choose the **sport** (Ice hockey, Football, Volleyball, Para ice hockey…) – the clubs are assigned to it and the match caption expects its players. For each team set the **club in the database** (it offers a similar one you already have), the **code letter** (used if the club already has one) and the **text after the name** (*of Kladno* – in Czech the app declines the town itself).
3. Switch between the teams with the tabs above the table. In the table you can rewrite anything, switch a row off or **⇄** swap first name and surname – for one player, or with *⇄ Swap all* in the table header for the whole team at once. *Save and add to database* shows a summary, *Back* at the top closes the roster. The same code (B12) for two people is marked red and the roster can't be saved until fixed. Each team shows how many numbered players and other people were read – for a quick check against the sheet. The original sheet is on the right, the preview of the codes in the form `K12⇥Jan Novák z Kladna` with the sport is below the table. The save buttons float at the bottom. The match caption is created only if you tick *Create the match caption too*. **Check against the sheet:** above the table you see how many players are on the sheet and how many will be exported. A player whose number could not be read is read once more from an enlarged photo. If that does not help, the player stays in the table in orange without a number: fill it in and the player is switched on. The app also points out a missing row, a number that is hard to read and differences from the club roster in the database. It is only advice, you can always save. Players are sorted by number, with goalkeepers at the top. *As on the sheet* above the table keeps the original order.
4. Save:
   - *Save file for Photo Mechanic* opens a window where you choose where to save the `.txt` for Code Replacements (it starts on the Desktop). Nothing is saved into the program folder by itself,
   - *Save and add to database* also fills the rosters and can **create the match caption** right away,
   - *Cancel* discards everything without saving.

The two teams of one match must have **different code letters** (otherwise the codes would overwrite each other in Photo Mechanic) – the app warns you. Different clubs from different matches may share a letter; they don't get mixed in the database.

**Transfers from the match report.** When a player or coach is listed for a different club than in your database, a *Transfers* overview appears above the table: name, old and new club and jersey numbers. Ticked people transfer when you save and add to the database. They stay only in the new club and colleagues get the change too; right afterwards you can *Undo* it all. Anyone you untick stays in the database in the original club with the original number, is still included in the Photo Mechanic codes for the match, and will not be ticked in advance next time. Likely mistakes are not ticked either: a namesake, a different sport, a reserve or youth team of the same club, a report older than 60 days, a later transfer or swapped teams. A national team does not count as a transfer. No transfer is offered between clubs of different sports: if Jan Novák is a footballer in the database and an ice hockey report lists a player of the same name, the footballer stays unchanged and the hockey player is saved separately as “Jan Novák (HC Olomouc)”. Captions and Photo Mechanic show just Jan Novák. If the sport of a club is not known, the transfer is offered unticked.

**Match sheet from your phone.** Just photograph the sheet with your phone. The app on your Mac reads it and the roster waits on the *Roster from match sheet* page under **From your phone**.

1. **Linking (once).** On the *Roster from match sheet* page click *Link phone* at the top and point the phone at the QR code. Add the page to your home screen. An administrator with administration already linked to the phone needs no linking and finds it right there (*Poslat zápis o utkání*).
2. **Sending.** *Photograph the sheet* or *Choose a photo or PDF*, add more pages if needed, then *Send to my Mac*. Without a connection the sheet waits on the phone and is sent later.
3. **Checking.** Either on the Mac (*Open* under From your phone), or directly on the phone under *To check*: correct a name or number, untick anyone who should not be there, then *Approve and add to database*. The Mac saves it just as if you had clicked there.
4. **Roster history** including the codes for Photo Mechanic is on the phone too, and the codes can be copied.

The Mac does the reading and saving, so Popisky must be running on it. The phone shows only your own rosters. Sheets travel encrypted and a colleague's phone has no access to the database. If you lose the phone, click *Unlink* on the Mac.

**Administrator – turning it on for colleagues (once).** On GitHub create a new **private**, empty repository just for match sheets (for example `popisky-zapisy`) and an access token that may read and write the contents of **that repository only**. Enter both in *Roster from match sheet → Linked phone*. The app checks that the token cannot open the database, and colleagues are offered linking after synchronisation.

**Preview and history.** While checking, the original sheet is shown next to the table (click to enlarge). You can also just drag the sheet onto the page. Every saved roster goes to **Roster history** at the bottom of the page with a preview, competition, round and date – *Open* puts it back in the table so you can edit and save it again (the record is updated). *Delete* only removes it from history; codes in Photo Mechanic and the database stay unchanged. The history is only on your computer and is backed up with the database.

---

## 10. Sharing with colleagues, backup

*Database → Sharing*

**What is shared:** the people database – names, group, party, role, face crops, learned faces, rosters. Photos and their captions are **not** shared.

**Automatically via private GitHub** (Shared database with colleagues card):

1. The repository is prefilled (`kvbgcvh2dt-maker/popisky-databaze`, private).
2. **My name in sharing** – different for each colleague.
3. The **access token** (`github_pat_…`) is sent to you by an administrator. Save it and click *Check connection*.

Then the app syncs by itself: **at start**, **every 15 minutes** it downloads colleagues' news, it **uploads your changes shortly after you finish** (at most once every 5 minutes, so GitHub isn't overloaded with 10–20 colleagues) and **on close** it uploads the last changes. When the app isn't running nothing syncs – it catches up at the next start. While it syncs, **⟳** spins at the bottom left; click it to sync now.

**For the whole team:** sharing is built for 10–20 colleagues at once. Everyone writes only into their own part of the shared database; when two write at the same moment, the app notices and repeats the write, and anything that would still get lost is sent again at the next sync. Colleagues' data are downloaded only when they changed. If GitHub temporarily limits requests, the app waits a while and continues by itself.

Nothing is overwritten; databases complement each other. Renames, merges and deletions for everyone are done by **administrators** (chapter 11); others send proposals.

**Advanced – people I don't want to share:** people on this list are not sent to colleagues (nor their renames). What colleagues received earlier stays with them.

**As a file:** *Export database* creates a `.zip` (e-mail, AirDrop…) – choose groups and clubs, or **All** with one click; *Choose database file…* shows a preview, then *Merge*.

**Backup:** *Back up database* saves everything (faces, rosters, learned data, captions, settings) into `Popisky/Zálohy`; the app also backs up by itself once a day (last 3 kept). *Restore from backup…* returns that state – the current one is backed up first. Copy a backup to an external drive from time to time.

*How to create an access token (administrator):* GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token (directly: github.com/settings/personal-access-tokens/new). *Repository access:* only `popisky-databaze`; *Permissions → Contents:* **Read and write**.

---

## 11. Administration (administrators)

The **Administration** section in the sidebar (Database editing, Statistics) is hidden – only administrators see it.

- **How to become an administrator:** *Settings → My role in the shared database*. The **main administrator** verifies once with *I am the main administrator – verify with key (.pem)* and the file `Popisky-soukromy-klic.pem` (the key is neither stored nor sent anywhere). A **colleague** clicks *Request administrator role* (sharing must be set up). The request appears to administrators in *Database editing*; once any administrator approves it, the colleague's app offers a **restart** within a minute and the Administration section appears.
- A colleague **needs no other key** – the same sharing access token as everyone else is enough. The app creates the administrator signing key itself and stores it in the Keychain.
- **Removing:** in *Database editing → Administrators* any administrator can remove a deputy (*Remove*); the main administrator cannot be removed. Their further fixes are then rejected by everyone; earlier ones can be reverted in *Fix history*. In case of misuse of sharing, create a new access token on GitHub and send it only to trusted colleagues.
- **Administrators' fixes** (rename, merge two people, delete a person or one face) are **applied for everyone**. Others send **proposals to approve**.
- **Possible duplicates:** the same person written differently (“Andrej Babis” / “Babiš Andrej”); for people with photos the app also compares faces.
- **Fix history:** who, what and when; an administrator can revert a fix.
- **Problem reports:** what colleagues report from the app (*Settings → Report a problem – diagnostics*) appears here with the description, app version and diagnostics size; a dot shows at *Database editing*. *Download* saves the diagnostics to `Popisky/export/Hlášení`, *Done* (with an optional note) moves it to the **History** tab. All administrators see the history, can search it (name, description, note, version) and open diagnostics they downloaded later.
- **Player transfers:** anyone can transfer a player and it applies for everyone at once. Administrators see it in *Database editing → Player transfers* (who, when, from where to where); new transfers by colleagues are highlighted and a dot shows at *Database editing* until you click *Got it*. Undo a mistaken transfer with *Undo* – the player returns to the original club for everyone.
- **Statistics** (2.7.0): *How well the program recognises* (photos without review, faces recognised on their own, mistakes, time saved, 12-week chart), *People* (most photographed, who gets mixed up, who needs more photos – *Add photos*), *Events* and *Team* (version, mini chart, success rate). Only numbers and names of people are counted – no photos or captions.
- **Database editing** (2.7.0) has tabs *To do* (proposals, duplicates, reports, *Database quality*), *People*, *Colleagues*, *History* and *Tools*. Database quality finds suspicious names, people without a face photo or group, players without a club and two players with the same number at one club.
- **Database health** (2.9.2, top of *To do*): what share of people has no issue and what to fix first. *Fix* takes you straight there. Face photos count once you have checked them. **Clubs and rosters** (2.9.2, *Clubs* tab): when each roster last changed, how many players are ready (a number and at least 4 face photos), who is missing what, and clubs that are probably stored twice under different names. Nothing is merged automatically.
- **Hidden findings, search and people** (2.9.1): what you mark *It's fine* is under *Hidden* in To do and *Show again* brings it back. The **fix history** can be searched by name, colleague or date. In **People**, clicking a row opens the person for editing if they are already in your database.
- **Why isn't he recognised? (2.7.9):** in Database → edit person – re-tests the person on all photos where he is identified and explains why not and what to do.
- **What an admin's change reaches everyone with (2.7.8):** people, face photos, forgotten learned faces, clubs (rename, merge, delete, PM letter, sport), groups (rename, merge, delete, type), parties (rename, delete), jersey numbers and transfers. A colleague who was offline for a long time gets the correct state and brings back no old names or deleted items.
- **Undo for everyone (2.9.2)** restores the original value for you and your colleagues: a person's details, jersey numbers, a deleted face (while it is in the bin), a club's code and sport, a group's type, and renames. The confirmation shows what will be restored. A newer edit takes priority and stays. Merges, deleted clubs, groups or parties, and edits from older versions that did not store the original value cannot be undone.
- **PM code letter** (2.7.7): changing a club's letter (e.g. L → C) changes its players' codes immediately (C17); then load a new *Export for PM* into Photo Mechanic.
- **Suspicious face photos** (2.7.6, To do): *Check face photos* goes through face photos and learned faces and shows those that could attract wrong captions – no face (back of head, helmet), back of head / logo, side view / small, unlike the person's other photos. *Delete photo* moves it to the bin and the deletion reaches colleagues; *It's fine* hides it. Nothing is deleted automatically.
- **People in the shared database** (in Database editing): everyone colleagues share, who shares them, how many photos they added and whether the person is also in your database; with search and a group filter.

Every fix is **digitally signed** with the administrator key – a colleague without rights cannot forge it, even with access to GitHub.
- **Admin tools** (*Edit database → Admin tools*, 2.6.0): **Check (Doctor)** of the shared database with one-click fixes (sent as signed corrections), **colleague status** (app version, admin-list version, accepted/rejected corrections, last sync), **remote commands** (re-download, re-apply corrections, recompute learned faces, unify names), **clear a person's learned faces for everyone**, **undo transfers by a colleague**, **re-sign the admin list with the main key (.pem)** and **minimum app version**. After updating to 2.6.0, re-sign once and run *Check*.
- **Merging people cannot be undone.** Admin requests show a key fingerprint – compare it with the colleague before approving.

---

<!-- jen-spravci -->
### Administration from a phone (iPhone)

You can see the shared database and make fixes from an iPhone too, without the App Store.

1. *Database editing → Administration from a phone → Link phone* shows a QR code.
2. On the iPhone point the Camera at it, open the link in Safari and choose *Share → Add to Home Screen*.
3. On the phone you have **Overview** (people, photographers, groups), **People** (search, detail), **Checks** (different spellings, similar and swapped names, upper/lower case, different parties and roles among colleagues, missing roles) and **Fixes**.

**The same findings as on the Mac (2.9.2).** Checks on the phone now come straight from *Possible duplicates* and *Database quality* in Popisky on your Mac, including what you hid with *It's fine*. *It's fine*, *Show again* and *They are different people* tapped on the phone are applied on the Mac at the next sync. The top shows how old the findings are; if the Mac hasn't run for more than 2 days, the phone says so. Differences between colleagues (group, party or role) are listed separately and not counted. People you don't share are not sent to the phone.

**Fixing without the computer (2.9.2).** The overview shows *Database health*; tap an item to go to what needs fixing. Checks have four parts: *findings* (with the same filters as on the Mac; you can add a player's club or change a club code), *clubs* (who is missing a number or a photo, change a number, rename, possible duplicates), *face photos* (suspicious photos with a preview; the check runs on the Mac and the result arrives with the next sync) and *mix-ups* (who the app confuses). If the Mac cannot carry a request out, the reason is shown with the fix. Adding photos, restoring a backup and keys stay on the Mac. The mobile page is in Czech.

**Small photos next to people (2.9.3).** People now shows a small face photo next to each name. Your Mac prepares them while syncing; a large database may take several syncs. People without a photo show their initials. People you do not share are not sent to the phone.

Fixes from the phone (rename, merge, delete, group, party and roles) are sent as a proposal. **Popisky on your Mac signs and distributes them at the next sync** – the administrator key never goes to the phone. So fixes are applied once Popisky runs on your Mac (it syncs every 15 minutes). If you lose the phone, use *Unlink phone*: the existing link stops working.

*Once at the beginning* the owner of the `popisky` repository on GitHub must turn on Pages: *Settings → Pages → Build and deployment → Deploy from a branch → main / docs → Save*.

<!-- /jen-spravci -->
---

### When something doesn't work – report a problem

*Settings → Report a problem – diagnostics* (or the **Report a problem** link at the bottom left under the copyright): briefly describe what happened and click **Send to administrator**. The app attaches diagnostics – app and macOS version, settings, captions, rosters, error log with full traces and the last run; access keys and tokens are never included. Problem photos from the last run (error, to check, no face found; at most 12, downsized) are attached automatically with an analysis of what the app saw – even if you restarted the app in between. After sending, the app shows how many photos were attached. Colleagues with sharing can see the report and its photos too. Mark a specific problem photo in Review with **Add to diagnostics** – it is attached first.

The report goes through the private shared database – in the app only administrators see it in *Database editing → Problem reports*, where they download it (saved to `Popisky/export/Hlášení` and shown in Finder) and mark it *Done* once solved – with a note on how it was solved. The report moves to **History** (who reported it and when, who resolved it and when, the note); the diagnostics file itself is removed from the shared database to save space, and whoever downloaded it keeps it (*Show diagnostics*). Without sharing, the diagnostics file is just saved and shown in Finder – send it by e-mail. *Only save the file* creates diagnostics without sending.

**Report status and messages.** Your reports are in *Settings → My reports* with their status: **Sent → Received → In progress → Being fixed → Solved**. When an administrator changes the status or writes to you, a dot and a notice appear at *Settings*. *Open* shows the whole conversation and you can reply or add details (e.g. when the problem persists). In *Database editing → Problem reports* the administrator clicks *Open*, picks a status and writes a reply; *Solved* closes the report and moves it to History with the whole conversation. Messages go through the shared database, so they arrive with the next sync (usually within minutes).

---

## 12. Updates and models

Automatic updates are on by default; when a new version is downloaded a window shows what's new (it takes effect after restart). In Database: *Select all*, close the no-photo bar with ✕, click a club card to open its roster.

*Settings → Updates*

- The app watches for new versions (every few hours, even while running) and prepares them; they are applied at the next start, or right away with *Restart and finish*.
- Every update is **digitally signed** and verified by checksum, downloaded over https only.
- **Skipped versions are fine** – every update contains the whole program. After start you see **what's new** in all skipped versions (history: *Settings → Guide → What's new*).
- If a new version doesn't start, the launcher returns the previous one. Your data are never changed by an update.
- *Recognition models:* the top line shows whether models are up to date and when this was last checked; *Check for new models* checks right away (otherwise the app does it every few hours). A newer version of a downloaded model is installed with *Update* – a model you don't use is not switched on by that. New models are offered with a *Download and use* button (with accuracy, licence and size); only models marked as recommended by the publisher download by themselves. After switching, learned faces are recalculated and you can go back any time with *Use*. Every downloaded model is first verified by a check computation – if it would compute incorrectly on the computer (e.g. older OpenCV), it is not used.
  - **EdgeFace Base** (available since 2.0.9): more accurate face recognition, especially in profile and from other angles – 95% vs 88% for SFace in the CPLFW test, about 1.5× slower. Needs OpenCV 5. Recommended since 2.7.1 – anyone who never picked a model gets it downloaded and switched on automatically after the update.
- **New models:** when a better recognition model comes out, it ships with an update (signed like the program). A new model is first only **offered** (Settings → Recognition models) so the administrator can try it on their own photos. Once it proves itself it is published as **recommended** – then the app downloads it for everyone, recalculates learned faces and tells you in *What's new*.

---

## 13. Settings

- **My details:** author, copyright and source (newsroom or agency) – added to every photo unless the caption says otherwise. **My default caption** from .XMP.
- **Writing into photos**, **language**, **guide**, **what's new**, **Restart the app**, **Default settings**.
- **Disk space:** what takes how much and *Free up space* (deletes the previous program version, tool documentation and old logs – never photos, database or backups). The app also tidies up after each update. Most of the size is Python with libraries (~150 MB) and recognition models (~40 MB) – that's fine.
- **My role in the shared database** (administrator request).
- Advanced in `nastaveni.txt`: recognition sensitivity (`JISTA_SHODA`, `MOZNA_SHODA`), how long to keep records (`ZAZNAMY_DNU`) and more.

---

## 14. Data protection and security

**Your data:** face prints are biometric data. They are in the `databaze/` folder (accessible only to your account on the Mac) and – if you turn on sharing – in the colleagues' private repository. Delete a person in the app; an administrator deletes them for everyone.

**The program:**

- The window talks to the program only inside the Mac (127.0.0.1) and web pages in a browser can't reach it: a random secret key for each start, checks of address and request origin, a strict page security policy. All interfaces are tested with malicious data.
- Updates and administrators' fixes are digitally signed; everything from the network only over https with a verified certificate.
- Packages (database, backups, updates) are checked against dangerous paths, “zip bombs” and huge files. Only real JPEGs are processed (not links to other files).
- The sharing access token and the administrator signing key are in the **macOS Keychain**.
- The program never deletes photos by itself and never opens programs or scripts.

**What you should watch:** never publish the private key `Popisky-soukromy-klic.pem` or the GitHub access token; send the token only to colleagues you trust, and if it leaks, delete it on GitHub and create a new one. The app is not signed with Apple (that requires a paid Apple Developer account), so the installation unblocks it – take the installer only from your administrator.

---

## 15. When something doesn't work

- The quickest way is *Settings → Report a problem – diagnostics* – the administrator gets your description and the diagnostics.
- Or write to **info@lukaskabon.cz** (in the app *Settings → About → Write e-mail*).
- Attach the files `.aktualizace/aplikace.log` and `.aktualizace/spoustec.log` from the Popisky folder (show hidden files in Finder with ⌘⇧.).
- *Settings → App → Restart the app* often helps.
