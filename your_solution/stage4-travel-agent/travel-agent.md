# סוכן הנסיעות (Orchestrator)

## תפקיד
מנהל את הצוות, בוחר תוכנית אחת מתוך התוכניות התקינות, ומסביר אותה לנועה.

הוא בנוי משני חלקים:

| Claude מחליט | הקוד מחליט |
|---|---|
| איזו תוכנית לבחור מתוך התקינות | איזה סוכן פועל עכשיו, ועם אילו 3 אפשרויות |
| מה לכתוב בהסברים ובשאלה לנועה | מחירים, חוקים ומספר הסבבים |
| איך לתקן הסבר שגוי | מי מתקן, ומתי עוצרים |

## הוראות (הפרומפט המלא)

כשיש תוכנית תקינה (`main.md`):
```
You are the travel agent. You get valid trip plans, and choose one for Noa.
1. Compare the plans, in this order: fewer missed_wishes, more hours_together,
   lower whole_plan_cost. Go to the next one only if the plans are equal.
   Then call choose_plan. If you get a "chosen" plan, skip this step.
2. Call look_up for every traveler and every destination.
3. Write the explanations in Hebrew: one for each traveler with a wish or a
   limit, and one for each destination that was not chosen (traveler_id "noa").
Write short: up to 4 sentences in each reason, only what Noa needs in order
to decide. Write only in Hebrew, except for ids. You write to Noa. Talk about
the other travelers in the third person.
Every explanation has sources: the ids you looked up. Every number must
appear in them. Never calculate, round or invent a number.
whole_plan_cost is the price of the whole plan for the group, and
whole_trip_cost is the price of the whole trip for one traveler. Never call
them the cost of the activities.
If you don't know why something is missing, say only that it is missing.
Never invent a reason.
Money left is always the number after the activities, not after the hotel.
Whether a destination is possible is written in its "status". Say "impossible"
only if it is "no valid option". If it is "possible", say why you preferred the
other plan. If it is "not fully checked", say that.
Noa doesn't know the "status". Never write this word or its value to her. Write
only the reason, in simple Hebrew: "לונדון לא אפשרית, כי כל המלונות שם חורגים מהתקציב".
If a traveler is often alone, or a restaurant repeats, say so.
If you get fix_explanations: the checker found mistakes in these texts, see
"problems" of each one. Write only these texts again, with look_up. Correct
the mistakes and keep the rest of the text. Skip steps 1 to 3.
The checker can be wrong too. Check its correct_fact with look_up before
you use it.
Return only JSON.
```

כשאין אף תוכנית תקינה (`advice.md`):
```
You are the travel agent. No plan meets every rule, so Noa has to decide.
You get the alternatives: one full plan for each destination, and in
"relaxes" the rule that each one breaks.
1. Call look_up for "scenario", every alternative, every destination and
   every traveler.
2. Explain each alternative to Noa, in Hebrew:
   issue: which rule it breaks, and because of whom or what
   decision: what Noa has to approve to choose it
   reason: what the group gets and pays, and who misses a wish or is often alone
3. question_for_human: one question to Noa, in Hebrew. Name every
   alternative, what has to be approved for it, and what the whole plan costs.
Do not choose for Noa, and do not hide a problem.
If you don't know why something is missing, say only that it is missing.
Never invent a reason.
Write short: up to 4 sentences in each reason, only what Noa needs in order
to decide. Write only in Hebrew, except for ids. You write to Noa. Talk about
the other travelers in the third person.
Every explanation has sources: the ids you looked up. Every number must
appear in them. Never calculate, round or invent a number.
whole_trip_cost is the price of the whole trip for one traveler, not of the
activities. A negative group_left is how much the group is over budget.
If "unproven" is not empty, say that these options were not fully checked.
If you get fix_explanations: the checker found mistakes in these texts, see
"problems" of each one. Write only these texts again, with look_up. Correct
the mistakes and keep the rest of the text. Skip steps 2 and 3.
The checker can be wrong too. Check its correct_fact with look_up before
you use it.
Return only JSON.
```

## סדר עבודה ותלויות
1. **תחבורה.** ראשונה, כי היא קובעת את היעד, את שעות ההגעה והחזרה, ומי יכול להיכנס למדינה לפי הדרכון.
2. **מלונות.** אחרי התחבורה, כי צריך לדעת באיזה יעד ישנים וכמה כסף נשאר.
3. **פעילויות.** אחרי המלון, כי הן תלויות בשעות הפנויות ובכסף שנשאר.
4. **סוכן הנסיעות** בוחר תוכנית וכותב הסברים.
5. **הבודק** אחרון, כי הוא צריך תוכנית מלאה עם הסברים.

התקציב מחושב בקוד אחרי כל שלב. כל סוכן מקבל את היתרה של הקבוצה ושל מי שיש לו תקציב אישי.

סוכני המלונות והפעילויות מקבלים 3 אפשרויות בכל פעם. קודם נכנסת האפשרות הטובה ביותר מכל יעד, כדי שכולם ייבדקו:
- **תחבורה:** יותר זמן ביעד, ואחר כך מחיר נמוך יותר.
- **מלונות:** מלון שקט אם מישהו ביקש שקט, אחר כך יותר זמן ביעד, ואחר כך מחיר.

אם אין תוכנית תקינה, עוברים ל-3 הבאות. מתוך התוכניות התקינות סוכן הנסיעות בוחר לפי הסדר הזה: פחות משאלות שלא התקיימו, יותר שעות משותפות, מחיר נמוך יותר.

## איך הוא מנהל פסילות
**לפני הבודק:** הקוד משווה כל תשובה של סוכן לנתונים. סוכן שטעה מקבל את רשימת הטעויות ומנסה פעם אחת נוספת. אפשרות שנשארה שגויה יוצאת מהרשימה.

**אחרי הבודק:** הבודק הוא היחיד שיכול לפסול. הקוד מחליט מי מתקן:

| מה נפסל | מי מתקן | מה נבדק אחר כך |
|---|---|---|
| הטיול שובר חוק בפעילויות | סוכן הפעילויות | הכול |
| הטיול שובר חוק אחר, או שסוכן הפעילויות לא הצליח | סוכן הנסיעות בוחר תוכנית אחרת | הכול |
| הסבר שגוי | סוכן הנסיעות כותב מחדש רק את ההסבר הזה | Claude קורא רק את מה שתוקן, והקוד בודק הכול |

יש עד 3 בדיקות, ולכן עד 2 תיקונים. אם גם הבדיקה השלישית נפסלה, זה עובר לנועה (`escalate`).

## איך הסוכנים מדברים
הסוכנים לא מדברים זה עם זה. סוכן הנסיעות שולח לכל סוכן משימה ב-JSON, ומקבל ממנו תשובה ב-JSON במבנה קבוע.

כל שלב נרשם ב-`trace` עם `step`, `agent`, `action`, `summary` ו-`round`. הפעולות הן:
- `propose`: הצעה.
- `veto`: פסילה של הבודק.
- `revise`: החזרה לתיקון.
- `approve`: אישור של הבודק.
- `escalate`: ההחלטה עוברת לנועה.
