# Privacy

_Last changed: 2026-12-30. O'zbekcha matn pastda._

**Azizx Grow Castle Auto-Bot** has no accounts, no advertising and no usage statistics. Settings stay in `config.json` next to the script.

## Error reports

They are off until you answer "Yes" to the question at the first start. Change the answer with `python growcastle_bot.py --reports on` or `--reports off`.

| Sent | Not sent |
|------|----------|
| Type and text of the error | Your name, the names of the user account and the computer |
| Places in the program's own code where it happened | Files, folders and their paths |
| Version of the program | Game account, LDPlayer instance name, `config.json` |
| Versions of Windows and Python | Screenshots, passwords, keys |

Paths, names in quotes, e-mail and IP addresses are cut out of the error text before it is sent, and once more on the server. This is done
by pattern, so an unusual error text could still contain a word from your computer.

**Way of a report:** your computer, then a small server of the author at Cloudflare, then a private Telegram chat that only the author reads.
Like every internet connection, this one shows Cloudflare your IP address. The author's server uses it for a minute, in memory, to stop floods. It does
not store it and does not put it in the report. The server keeps only a code of the error and how often it came, for 90 days.
The message in Telegram stays until the author deletes it. Reports have no user number, so they cannot be matched to a person.
They are used only to fix errors and are not sold or given to anyone else.

Questions: [open an issue](https://github.com/odam-0/azizx-growcastle-bot/issues).

## O'zbekcha

**Azizx Grow Castle Auto-Bot** dasturida akkaunt, reklama va foydalanish statistikasi yo'q. Sozlamalar skript yonidagi `config.json` da qoladi.

Xato hisoboti siz "Ha" demaguningizcha yuborilmaydi. Javobni `python growcastle_bot.py --reports on` yoki `--reports off` bilan o'zgartirasiz.

- **Yuboriladi:** xato turi va matni, dastur kodining qayerida bo'lgani, dastur versiyasi, Windows va Python versiyasi.
- **Yuborilmaydi:** ismingiz, foydalanuvchi va kompyuter nomi, fayllar va ularning yo'li, o'yin akkaunti, LDPlayer oynasi nomi, `config.json`, ekran rasmi, parollar.

Yo'llar, qo'shtirnoq ichidagi nomlar, email va IP manzillar xato matnidan yuborishdan oldin va serverda yana bir marta o'chiriladi. Bu andoza
bo'yicha qilinadi, shuning uchun g'ayrioddiy xato matnida kompyuteringizdagi biror so'z qolib ketishi mumkin.

Hisobot muallifning Cloudflare'dagi kichik serveri orqali faqat muallif o'qiydigan Telegram chatiga boradi. IP manzilingizni Cloudflare ko'radi,
muallif serveri uni bir daqiqa xotirada ishlatadi, saqlamaydi va hisobotga yozmaydi. Serverda xato kodi va soni 90 kun turadi, Telegram'dagi
xabar muallif o'chirguncha qoladi. Hisobotlar faqat xatoni tuzatish uchun, hech kimga sotilmaydi va berilmaydi.
