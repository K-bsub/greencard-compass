# Testing the site with people

For week 17 of the [plan](plan-20-weeks.md). The goal is to find where people get stuck, not to hear if they like the site.

**This repository is public. Don't put names, priority dates or notes about a person in it.** Keep notes in the folder
`user-test-notes/`. Git ignores it, so it never goes to GitHub. If the project is in OneDrive, OneDrive still
copies it to your private account.

## Who to ask

Ask 5 to 8 people. Try to have:

- at least one person from India or China with a long wait
- someone with a family category, and someone with an employment category
- someone who has never read a Visa Bulletin
- someone for whom English is a second language
- at least three people who use their phone

Don't ask only people who know this project.

## The invitation

> Hi! I made a free website that shows green card cutoff dates and estimates when someone's turn may come. Before I tell more
> people about it, I want to see where it is confusing. Could you try it for about 20 minutes, with me watching or on a call?
>
> You don't need to know anything about visas, and you don't have to tell me anything about your own case. I'm testing the
> website, not you.
>
> Which day works for you?

Don't send the link yet. The first look is useful, and it happens only once.

## How to run a test

1. **Before:** open the site yourself and check the answers below. They are for the January 2027 bulletin and change with
   each new one.
2. **Say this first:** "Please say out loud what you think and what you are looking for. If something is confusing, that is the
   website's fault, and it is what I want to find. I won't help right away, because I want to see what happens without me."
3. **Ask if you may take notes.** Don't record without asking.
4. **Send the link:** https://k-bsub.github.io/greencard-compass/
5. **Read the tasks out loud, one at a time.** Then wait. Don't explain and don't point.
6. **If they ask you something,** answer with "What would you expect?" Help only after about 2 minutes, and write down that you did.
7. **Write down what they do and say**, in their own words. "Scrolled past the menu twice" is better than "menu unclear".

## The tasks

| # | Read this out loud | Right answer in January 2027 | What it tests |
|---|---|---|---|
| 1 | Look at this page for a few seconds, but don't click. What is this site for? Who is it for? | It shows visa cutoff dates, for people who wait for a green card | First impression |
| 2 | Your sister is a US citizen and asked for a green card for you. The category is F4, and you were born in the Philippines. What is the latest cutoff for approval? | May 15, 2009 | The three choices |
| 3 | Someone born in India has category EB-2. Their priority date is March 1, 2014. Has their turn for approval come? | **No.** The cutoff is the same day, and a date must be earlier | The most important rule |
| 4 | For the same person: what happened to this cutoff in October 2022? | It moved back, from December 1, 2014 to April 1, 2012 | The chart and its table |
| 5 | They want to send in their application this month, from inside the United States. Which of the two tables counts? | Dates for Filing. So they could apply, because that cutoff is January 15, 2015 | The two tables |
| 6 | Another person: India, EB-2, priority date June 1, 2015. When could their green card be approved? | April 2027 to November 2030 | Finding and using the Predictor |
| 7 | Explain that answer to me as if I were this person. Is it certain? | A range, not a promise. About 1 in 10 similar waits was longer | If the range is understood |
| 8 | How likely is it within 2 years? And how likely is it that the cutoff moves back within a year? | About 70%, and about 30% | The dots and the table |
| 9 | What does each of the three pictures tell you? | In their words: when, how likely, and how far the cutoff still has to go | The pictures |
| 10 | If you like, try your own category and date. You don't have to show me. | | Real use |

**Then ask:**

1. What was the most confusing part?
2. Which picture helped most? Which one could go?
3. How much would you trust this answer, and why?
4. What would you do next, after seeing it?
5. What is missing?

Question 4 matters. If someone would quit a job or book a flight because of the answer, the page is too sure of itself.

## If you can't meet

A test by message finds less, but it is better than none. Send this:

> Here is the site: https://k-bsub.github.io/greencard-compass/
> Please try these three things and tell me what you find, and where you got stuck:
>
> 1. Someone born in India has category EB-2 and the priority date March 1, 2014. Has their turn for approval come?
> 2. Someone else has the same category and country, and the priority date June 1, 2015. When could their green card be approved?
>    How sure is that?
> 3. What was the most confusing part?
>
> Were you on a phone or a computer? Please don't send me anything about your own case.

## The notes sheet

Copy this for each person, into `user-test-notes/`. Use a number, not a name.

```
Person: 1
Date:
Phone or computer, and browser:
Knew the Visa Bulletin before (no / a little / well):
English is a second language (yes / no):

Task | Right? (yes / with help / no) | Minutes | What they did and said
1    |                               |         |
2    |                               |         |
3    |                               |         |
4    |                               |         |
5    |                               |         |
6    |                               |         |
7    |                               |         |
8    |                               |         |
9    |                               |         |
10   |                               |         |

Most confusing part:
Picture that helped most / could go:
How much they trust it, and why:
What they would do next:
What is missing:
```

## What to do with the results

Make one list of problems for everyone together, without anything about a person. Count how many people had each problem.

| A problem is | When | In week 18 |
|---|---|---|
| Serious | Someone got a wrong answer and believed it, or could not finish a task. One person is enough. | Fix it |
| Medium | Two or more people needed help or much time | Fix it |
| Small | One person hesitated, or didn't like something | Fix it if it is easy |

**The test is passed** if all but one person get tasks 3, 6 and 7 right without help. If not, fix the page and ask two new people.

After 5 people, most problems have usually come up. If the last two showed nothing new, you can stop.
