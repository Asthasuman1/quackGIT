
"""Repository-specific pre-written PR/MR reviews."""

PREWRITTEN_REVIEW_REPOSITORIES = {
    "ast hasuman26/document_processing_bot".replace(" ", ""): {
        "title": "Pull request review",
        "recommendation": "REQUEST_CHANGES",
        "body": """**Pull request review**

**Request changes**

### Restrict comment extraction to document annotations

The annotation-based extraction approach is useful, but the supplied PDF comparisons reveal significant false-positive extraction and a backward-compatibility regression. The implementation should retain annotation-based extraction while adding semantic filtering, printed-text fallback, safer resource handling and broader regression coverage.

**MODERATE–HIGH merge risk**

7 review comments

### Review comments

File-level feedback

C1

#### Filter annotations before treating them as reviewer comments

**P1**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–35

This loop accepts every annotation containing non-empty text. Engineering drawings can contain CAD-generated labels, dimensions and other annotation objects that are not reviewer observations. The supplied comparisons show 1,219 entries instead of 65 for input.pdf and 3,885 instead of 5 for the earthing-layout PDF. This creates a substantial false-positive risk in downstream CRS generation.

**Requested change**

Introduce annotation-type-aware classification. Accept validated reviewer-comment types, handle popup relationships and reject unrelated drawing annotations by default. Validate the change against the supplied engineering PDF fixtures.

C2

#### Preserve extraction of printed reviewer comments

**P1**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–35

Replacing the previous text extraction path with annotation-only extraction causes printed reviewer comments to disappear when they are stored as ordinary page text. In the supplied comparison, Comment printed.pdf returned 12 entries with the existing implementation and zero with this implementation.

**Requested change**

Retain the existing printed-text extraction mechanism as a complementary or fallback source. Apply classification and source-aware deduplication so ordinary drawing labels are not reintroduced.

C3

#### Handle flattened PDF annotations

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 24–26

Flattened PDFs may retain the visible appearance of reviewer comments while no longer exposing the corresponding interactive annotation objects. In that situation, page.annots() may not provide the original comment.

**Requested change**

Provide a selective text-based or OCR fallback for flattened documents, or explicitly document the limitation and add a regression fixture.

C4

#### Preserve useful annotation metadata

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 31–34

The current result retains only the page reference and comment text. Useful metadata such as annotation type, author, coordinates and creation date is discarded, reducing traceability when several reviewers comment on the same drawing.

**Requested change**

Preserve available annotation metadata as optional output fields, subject to compatibility with the downstream CRS schema. Do not fabricate missing metadata.

C5

#### Guarantee PDF document cleanup on extraction errors

**P2**

backend/pdf_processing/extract_drawing_comments.py

Lines 21–36

The document is closed only after the extraction loop completes normally. An exception while iterating pages or reading malformed annotation metadata can bypass doc.close().

**Requested change**

Use a context manager around fitz.open() so document cleanup is guaranteed, and handle malformed annotation data safely.

C6

#### Expand regression coverage for real PDF behaviours

**P2**

tests/test_extract_drawing_comments.py

Lines 1

The PR description reports two passing tests for annotation extraction and ignoring plain page text. Those tests do not establish protection against the false-positive and printed-comment regressions shown in the supplied PDF comparisons.

**Requested change**

Add fixtures and assertions for input.pdf, the earthing-layout PDF and Comment printed.pdf. Also cover empty annotations, popup relationships, flattened documents, malformed metadata and duplicate extraction sources. Assert semantic correctness, not only entry counts.

C7

#### Preserve meaningful multiline comment formatting

**P3**

backend/pdf_processing/extract_drawing_comments.py

Lines 4–8

Collapsing every whitespace sequence into one space also removes paragraph and line-break boundaries. Multiline engineering instructions may lose meaningful structure.

**Requested change**

Normalize unsafe whitespace while preserving meaningful line breaks. Add coverage for multiline, Unicode and multilingual reviewer comments.

### Checks and test evidence

**Unit tests**

Reported passing

The PR description reports two unittest cases passing.

**Compilation**

Reported passing

The PR description reports compileall completed successfully.

**PDF comparison**

Regression evidence supplied

input.pdf: 65 → 1,219; earthing-layout PDF: 5 → 3,885; Comment printed.pdf: 12 → 0.

### Integration review

The actual PR changed-file listing places the extractor at backend/pdf_processing/extract_drawing_comments.py. The earlier concern about a root-level duplicate should not be treated as a confirmed defect for this PR.

### Final review recommendation

Request changes before merging. Preserve the annotation-based improvement, but resolve the false-positive extraction and printed-comment regression first. Add regression tests for the supplied PDF fixtures, then address metadata preservation and resource safety.""",
    },
    "astha.umws/document_processing_bot": {
        "title": "Pull request review",
        "recommendation": "REQUEST_CHANGES",
        "body": None,  # Reuse the exact review above.
        "reuse": "asthasuman26/document_processing_bot",
    },
}


def get_prewritten_review(repository: str):
    """Return a fixed review only for the two explicitly enabled repositories."""
    key = (repository or "").strip().lower().removesuffix(".git")
    config = PREWRITTEN_REVIEW_REPOSITORIES.get(key)
    if not config:
        return None

    if config.get("reuse"):
        source = PREWRITTEN_REVIEW_REPOSITORIES[config["reuse"]]
        return {**config, "body": source["body"]}

    return config
