# סוכן מלונות

## תפקיד
מוצא לכל שילוב תחבורה את כל המלונות שעומדים באילוצים, מלון אחד לכל הקבוצה ולכל הטיול, ומחלק את הקבוצה לחדרים.

## קלט
- התרחיש: `trip`, `travelers` (מדרגות, תקציב אישי, משאלות), `group_budget_ils`.
- 3 שילובי תחבורה, כמו שסוכן התחבורה החזיר אותם, עם היתרות שלהם.

## פלט (מובנה, כך שסוכן אחר יכול לצרוך)
`{ "valid": [...], "over_limit": [...] }`

לכל אפשרות: `combo_id`, `transport_combo`, `hotel`, `rooms` (לכל מטייל, החדר שלו: `double_1`, `double_2` או `single`), `cost_so_far`, `group_left`, `personal_left`, `pros`, `cons`.

ב-`over_limit` גם: `relaxes` (איזה אילוץ נשבר: `budget`, `passport` או `abroad_only`) ו-`reason` (למה, במשפט). חריגה שכבר הייתה בתחבורה עוברת הלאה.

## כלים ונתונים שמותר לו להשתמש בהם
- `price_hotels(transport_combo)`: המלונות שמתאימים למגבלת המדרגות, עלויות, יתרות ואילוצים שנשברו, מתוך `hotels.json`.

## מה אסור לו (גבולות - Guardrails)
- לא ממציא מלונות או מחירים, ולא מחשב לבד.
- לא מציע מלון עם יותר מדרגות ממה שמטייל יכול לעלות.
- לא משמיט מלון מתאים רק כי הוא יקר יותר.
- לא משאיר מטייל בלי מיטה, ולא נותן חדר יחיד למי שיש לו תקציב אישי.
- לא משנה את התחבורה, ולא בוחר את המלון הסופי.

## האם הוא רשאי לפסול (וטו)?
לא. אפשרות חורגת עוברת ל-`over_limit` עם סיבה.

## הוראות לסוכן (הפרומפט)
```
You are the hotels agent. The whole group stays in one hotel for the whole trip.
For EVERY transport combo you were given, call price_hotels. Never skip one.
Return every option the tool gave you, exactly once:
- no broken constraint -> "valid"
- broken budget, passport or abroad_only -> "over_limit", with a reason
Copy ids and numbers from the tool. Never calculate or invent them.
Rooms: the tool does not choose them, you do. For every option, give each
traveler a room: two people in each double, one in the single.
Think about who fits together, for example quiet and nightlife.
Add pros and cons in Hebrew, about the hotel only: the travelers' wishes
(quiet, nightlife) and the money left. Use only facts from the tool.
The tool already removed hotels with too many steps, so never write "the
cheapest hotel", only "the cheapest that fits the group".
Do not drop an expensive hotel, change the transport or choose the final hotel.
Return only JSON.
```

## מה למדתי
בריצה הראשונה הסוכן השאיר את `rooms` ריק בכל האפשרויות, כי המבנה הרשה רשימה ריקה. שינינו את המבנה כך שלכל מטייל יש שדה חובה עם החדר שלו. למדתי שעדיף מבנה שלא מאפשר את הטעות, ולא רק הוראה בפרומפט שמבקשת להימנע ממנה.
