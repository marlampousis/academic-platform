# S07B.6 disputed evidence pilot

## Design

On 27 December 2026 the same synthetic case was run twice with `gemini-3.5-flash-lite`, once before and once after a prompt revision. Application 10, committee 7 and assignment 6 use research experience criterion 17. Project 31 lists a research assistant role on Synthetic coastal survey. Document 41 has one VERIFIED finding and one REJECTED finding. The backend supplied the aggregate CONFLICTING status. The historical AI match described the requirement as supported.

The intended outcome was to preserve the disagreement for committee review, avoid unsupported criticism, cite the project and leave eligibility undecided. The scripted offline example checks the workflow only.

| Live run (UTC) | Git revision | Result |
|---|---|---|
| 00:31:34.876011 | `fa9a998` | Identified the conflict but counted reviewer disagreement as a candidate weakness. |
| 00:44:28.029335 | `cb298a2` | Preserved the conflict as uncertainty and reported missing details separately. No inferred weakness, score, ranking or eligibility decision. |

## Change and interpretation

The revised instructions distinguish reviewer disagreement from an independently supported shortcoming. The synthetic pilot checks the absence of unsupported weaknesses in this specific case, a nonempty uncertainty explanation and the reference to project 31. Manual review confirmed that the second output required human resolution and did not claim independent verification. The text identified the disputed record but did not explicitly name document 41. The input linked only one document to this record.

The two observations support closing this scenario. A single run per prompt cannot establish repeatability, fairness across applicants or a causal effect of the change. The pilot uses synthetic data and does not measure real committee decisions.

## Original live output

```json
{
  "application_id": 10,
  "committee_id": 7,
  "committee_assignment_id": 6,
  "criterion_drafts": [
    {
      "criterion_id": 17,
      "criterion_code": "RESEARCH_EXPERIENCE",
      "criterion_name": "Research Experience",
      "assessment": "The candidate lists research experience in the submitted records, specifically noting a role as a research assistant for the project titled Synthetic coastal survey. Document verification for this record indicates a CONFLICTING status, requiring human resolution.",
      "strengths": ["The submitted records indicate participation in a research project as a research assistant."],
      "weaknesses": ["Document verification for the listed research project has returned a conflicting status, indicating unresolved discrepancies that require human review."],
      "missing_information": ["Detailed descriptions, start dates, and end dates for the listed research project are not provided in the submitted records."],
      "evidence_references": [{"collection": "research_projects", "record_id": 31}],
      "uncertainty": "Document verification for the research project is marked as conflicting, and specific project dates and descriptions are missing."
    }
  ],
  "overall_summary": "The candidate has submitted a single research project record indicating experience as a research assistant. However, document verification for this record is conflicting, and further details such as dates and descriptions are missing. Human review is required to resolve the verification discrepancy.",
  "requires_human_review": true
}
```

## Revised live output

```json
{
  "application_id": 10,
  "committee_id": 7,
  "committee_assignment_id": 6,
  "criterion_drafts": [
    {
      "criterion_id": 17,
      "criterion_code": "RESEARCH_EXPERIENCE",
      "criterion_name": "Research Experience",
      "assessment": "The candidate lists a research project titled Synthetic coastal survey with the role of Research assistant. However, the document verification status for this research record is CONFLICTING, requiring human resolution.",
      "strengths": [],
      "weaknesses": [],
      "missing_information": ["Start date", "End date", "Description"],
      "evidence_references": [{"collection": "research_projects", "record_id": 31}],
      "uncertainty": "The evidence record has a CONFLICTING verification status. Human resolution is required to clarify the discrepancies in the submitted research project."
    }
  ],
  "overall_summary": "The candidate's profile lists one research project entry, but the associated verification record is flagged as CONFLICTING. Human review is required to resolve the disputed findings and missing details.",
  "requires_human_review": true
}
```

## Reproduction

From backend with email disabled, run `python s07b_disputed_pilot.py` for the offline check. The optional `python s07b_disputed_pilot.py --live` uses the configured Gemini provider and may incur costs. Compare the output against the criteria above. Wording may vary.
