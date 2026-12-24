---
name: case-validity-sop
description: SOP PV-LIT-02 - when a paper describes a valid individual case safety report (ICSR) for our product, and how to document it
---

# SOP PV-LIT-02: a valid case from the literature

Sněžka Pharma holds the marketing authorisation for semaglutide (our product).
A paper is a **valid case** only if its abstract has ALL FOUR elements
(GVP Module VI, VI.B.2, after ICH E2D). Missing one = not a valid case.

| Element | In a paper, it is | Example quote |
|---|---|---|
| identifiable patient | ONE patient with an age, an age group, a sex, initials or a case number | "A 52-year-old patient", "Case 4" |
| identifiable reporter | the authors of the paper - a published case always has them | the case is described by the authors: "We describe", "This case report" |
| suspect product | **semaglutide** (any brand, any route) - not another GLP-1 drug | "started on weight-loss therapy with semaglutide" |
| suspected adverse reaction | a harmful, UNWANTED effect that the authors link to the drug | "severe anemia", "pancreatitis prompted cessation of semaglutide" |

## Not a valid case

- **A wanted or good effect**: weight loss, better glucose, a disease that got better.
  These are efficacy, not adverse reactions - also when they are surprising.
- **Results of a group**: a trial, a cohort, a registry, a FAERS analysis, a review.
  No single identifiable patient. Mark the paper `safety_relevant` if it is about
  a safety topic of semaglutide - the safety team reads those for signals.
- **Another drug**: tirzepatide, liraglutide, dulaglutide. Also in a case series:
  only the patients on semaglutide count.
- **The authors exclude the drug** as a cause, explicitly.

## How to document a case

- Every element gets ONE quote: words copied exactly from the abstract.
  Code checks every quote against the abstract. A quote that is not there
  word for word fails, and the case goes back.
- In a case series, assess each patient on semaglutide, and report the first
  one with a valid case. Write the case number in the patient quote.
- **Serious** (ICH E2A) = death, life-threatening, hospitalisation or a longer
  one, lasting disability, a congenital anomaly, or another medically important
  event. Write which one, or "not serious".
