# Backend function index

Use your editor's search to find a Python function or API path. The left column opens the definition in the checked-out code. Start with the [change guide](working-on-mahatender.md) for complete workflows.

This snapshot covers named definitions under `backend/app`, including methods and nested functions. It excludes tests, migrations, and third-party code. API paths come from decorators and router prefixes, using the default `/api/v1` prefix. Notes use the function's docstring where available, with explanations for key workflow functions.

The calls column lists selected call expressions from each function body. A branch may skip a call, and the table cannot resolve dynamically selected functions. See the linked definition for conditions, arguments, and results. A dash indicates that the source supplied no summary or that no selected calls were found.

## ai/boq.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`excel_text`](../backend/app/ai/boq.py#L32) | The cells of all sheets as lines of text. | `data.startswith()`, `_xlsx_rows()`, `_xls_rows()` |
| [`_cell`](../backend/app/ai/boq.py#L39) | — | `value.is_integer()` |
| [`_xls_rows`](../backend/app/ai/boq.py#L45) | — | `xlrd.open_workbook()`, `book.sheets()`, `_cell()`, `sheet.row_values()` |
| [`_xlsx_rows`](../backend/app/ai/boq.py#L54) | — | `zipfile.ZipFile()`, `io.BytesIO()`, `book.namelist()`, `xml()`, `item.iter()`, `t.tag.endswith()`, … |
| [`_xlsx_rows.xml`](../backend/app/ai/boq.py#L57) | — | `book.getinfo()`, `ValueError()`, `book.read()`, `ElementTree.fromstring()` |
| [`_xlsx_cell`](../backend/app/ai/boq.py#L80) | — | `cell.iter()`, `e.tag.endswith()`, `text.isdigit()`, `_cell()` |
| [`read_boq`](../backend/app/ai/boq.py#L87) | {work, total}; a total that is not in the text is dropped. | `llm.complete_json()`, `Text()`, `re.sub()`, `Decimal()`, `re.findall()` |

## ai/doc_types.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`DocType.label`](../backend/app/ai/doc_types.py#L48) | The name the AI chooses from when it sorts the pages of a file. | — |
| [`DocType.wanted_words`](../backend/app/ai/doc_types.py#L52) | Words that mark a page holding this type's facts: its field names' words and its page_words, lower case. | `f.name.split()`, `dict.fromkeys()` |
| [`load_document_types`](../backend/app/ai/doc_types.py#L61) | — | `get_settings()`, `yaml.safe_load()`, `path.read_text()`, `DocType()`, `FieldSpec()` |
| [`_nullable`](../backend/app/ai/doc_types.py#L85) | — | — |
| [`_scalar`](../backend/app/ai/doc_types.py#L89) | — | `key.endswith()`, `_nullable()` |
| [`_object`](../backend/app/ai/doc_types.py#L94) | — | — |
| [`value_schema`](../backend/app/ai/doc_types.py#L107) | — | `_nullable()`, `_MAP.match()`, `m.groups()`, `_object()`, `_scalar()`, `_LIST.match()`, … |
| [`extraction_schema`](../backend/app/ai/doc_types.py#L125) | — | `_object()`, `value_schema()`, `_nullable()` |
| [`classification_schema`](../backend/app/ai/doc_types.py#L145) | — | `_object()` |
| [`map_rows_to_dict`](../backend/app/ai/doc_types.py#L155) | [{fy: "2023-24", amount_inr: 5200000}, ...] -> {"2023-24": 5200000, ...} | `_MAP.match()`, `m.groups()` |

## ai/evaluate_pipeline.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`merge`](../backend/app/ai/evaluate_pipeline.py#L89) | The bidder's files as one PDF, in name order, and where each one landed. | `pdfium.PdfDocument.new()`, `pdfium.PdfDocument()`, `path.read_bytes()`, `merged.import_pages()`, `GoldenPart()`, `true_type()`, … |
| [`template_criteria`](../backend/app/ai/evaluate_pipeline.py#L135) | The department template as a confirmed checklist would hold it (not saved anywhere). | `load_template()`, `SystemExit()`, `Criterion()`, `uuid.uuid4()`, `template.params_for()` |
| [`read_part`](../backend/app/ai/evaluate_pipeline.py#L156) | As app/jobs/extract_document.py does for a part whose type find_parts gave. | `get_settings()`, `doc_type.wanted_words()`, `asyncio.to_thread()`, `replace()`, `extract_document()` |
| [`run_pipeline`](../backend/app/ai/evaluate_pipeline.py#L191) | — | `time.perf_counter()`, `get_settings()`, `load_document_types()`, `hashlib.sha256()`, `stream_pages()`, `find_parts()`, … |
| [`run_pipeline.one`](../backend/app/ai/evaluate_pipeline.py#L217) | — | `read_part()`, `ReadPart()` |
| [`run_pipeline.judged`](../backend/app/ai/evaluate_pipeline.py#L252) | — | `judge()` |
| [`score_split`](../backend/app/ai/evaluate_pipeline.py#L317) | — | — |
| [`score_fields`](../backend/app/ai/evaluate_pipeline.py#L341) | The key values of each golden document, read from the part that covers its first page. | `checks()`, `_empty()`, `_field()` |
| [`_empty`](../backend/app/ai/evaluate_pipeline.py#L367) | — | `Extraction()` |
| [`_field`](../backend/app/ai/evaluate_pipeline.py#L371) | — | `same()` |
| [`overall`](../backend/app/ai/evaluate_pipeline.py#L380) | — | — |
| [`verdict_kind`](../backend/app/ai/evaluate_pipeline.py#L388) | right \| false_met \| false_not_met \| unclear (an UNCLEAR where a clear answer was due). | — |
| [`summarise`](../backend/app/ai/evaluate_pipeline.py#L399) | — | `add_usage()`, `estimate()` |
| [`gate`](../backend/app/ai/evaluate_pipeline.py#L442) | What fails the quality gate; [] = passed. | — |
| [`changes`](../backend/app/ai/evaluate_pipeline.py#L472) | — | — |
| [`evaluate_bidder`](../backend/app/ai/evaluate_pipeline.py#L488) | — | `asyncio.to_thread()`, `template_criteria()`, `Decimal()`, `UsageMeter()`, `run_pipeline()`, `verdict_kind()`, … |
| [`_git_commit`](../backend/app/ai/evaluate_pipeline.py#L525) | — | `subprocess.run()` |
| [`evaluate`](../backend/app/ai/evaluate_pipeline.py#L542) | — | `get_settings()`, `yaml.safe_load()`, `EXPECTED.read_text()`, `SystemExit()`, `asyncio.Semaphore()`, `asyncio.gather()`, … |
| [`evaluate.one`](../backend/app/ai/evaluate_pipeline.py#L553) | — | `evaluate_bidder()` |
| [`_usage_row`](../backend/app/ai/evaluate_pipeline.py#L578) | — | — |
| [`_pct`](../backend/app/ai/evaluate_pipeline.py#L588) | — | — |
| [`_each_run`](../backend/app/ai/evaluate_pipeline.py#L592) | — | — |
| [`report`](../backend/app/ai/evaluate_pipeline.py#L608) | — | `_pct()`, `_each_run()`, `_usage_row()`, `changes()` |
| [`_mean_usage`](../backend/app/ai/evaluate_pipeline.py#L685) | Per-step usage averaged over repeated runs: one run's cost, comparable with old runs. | `add_usage()`, `steps.setdefault()`, `share()` |
| [`_mean_usage.mean`](../backend/app/ai/evaluate_pipeline.py#L692) | — | — |
| [`_mean_usage.share`](../backend/app/ai/evaluate_pipeline.py#L699) | — | `mean()` |
| [`combine`](../backend/app/ai/evaluate_pipeline.py#L708) | Repeated runs of the same bidders as one run. | `Counter()`, `verdict_kind()`, `overall()`, `_mean_usage()`, `summarise()` |
| [`run_path`](../backend/app/ai/evaluate_pipeline.py#L754) | — | `Path()` |
| [`main`](../backend/app/ai/evaluate_pipeline.py#L758) | — | `sys.stdout.reconfigure()`, `argparse.ArgumentParser()`, `parser.add_argument()`, `parser.parse_args()`, `get_settings()`, `SystemExit()`, … |
| [`main.repeated`](../backend/app/ai/evaluate_pipeline.py#L793) | — | `evaluate()` |

## ai/evaluate_samples.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`true_type`](../backend/app/ai/evaluate_samples.py#L32) | '06_turnover_ca_certificate.pdf' -> 'turnover_ca_certificate' | `re.sub()` |
| [`checks`](../backend/app/ai/evaluate_samples.py#L37) | (what, expected, got) for the values the evaluation in step 7 will rely on. | — |
| [`same`](../backend/app/ai/evaluate_samples.py#L71) | — | `expected.keys()`, `got.keys()`, `same()` |
| [`evaluate`](../backend/app/ai/evaluate_samples.py#L79) | — | `get_settings()`, `yaml.safe_load()`, `EXPECTED.read_text()`, `load_document_types()`, `make_client()`, `asyncio.Semaphore()`, … |
| [`evaluate.one`](../backend/app/ai/evaluate_samples.py#L86) | — | `asyncio.to_thread()`, `extract_document()` |
| [`main`](../backend/app/ai/evaluate_samples.py#L140) | — | `argparse.ArgumentParser()`, `parser.add_argument()`, `parser.parse_args()`, `get_settings()`, `SystemExit()`, `asyncio.run()`, … |

## ai/extract.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Extraction.as_json`](../backend/app/ai/extract.py#L65) | — | — |
| [`_content`](../backend/app/ai/extract.py#L85) | — | `Text()`, `Image()` |
| [`_type_list`](../backend/app/ai/extract.py#L108) | — | — |
| [`classify`](../backend/app/ai/extract.py#L112) | — | `llm.complete_json()`, `Text()`, `_type_list()`, `_content()`, `classification_schema()`, `_count()` |
| [`extract_fields`](../backend/app/ai/extract.py#L133) | — | `llm.complete_json()`, `Text()`, `_content()`, `extraction_schema()` |
| [`recheck`](../backend/app/ai/extract.py#L156) | The stronger model reads again only the fields the first reading found but was unsure of, and only on the pages where it found them. | `_low_confidence()`, `replace()`, `extract_fields()`, `log.exception()`, `_count()` |
| [`_count`](../backend/app/ai/extract.py#L195) | — | — |
| [`_low_confidence`](../backend/app/ai/extract.py#L201) | — | — |
| [`_check_patterns`](../backend/app/ai/extract.py#L205) | Code checks what code can check: a GSTIN or PAN has a fixed format. | `re.fullmatch()` |
| [`extract_document`](../backend/app/ai/extract.py#L215) | — | `Extraction()`, `classify()`, `extract_fields()`, `_count()`, `recheck()`, `map_rows_to_dict()`, … |

## ai/find_parts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`page_notes`](../backend/app/ai/find_parts.py#L90) | The notes as they are kept with the file (`documents.page_notes`). | — |
| [`found_again`](../backend/app/ai/find_parts.py#L107) | What find_parts found, from notes kept by page_notes(). | `Found()` |
| [`_schema`](../backend/app/ai/find_parts.py#L112) | — | `_object()` |
| [`ranges`](../backend/app/ai/find_parts.py#L127) | Page labels -> documents. | — |
| [`_each`](../backend/app/ai/find_parts.py#L148) | — | `close()` |
| [`find_parts`](../backend/app/ai/find_parts.py#L166) | `pages` may arrive one by one (app/ai/pages.py stream_pages): each batch is sent as soon as it is full, while the later pages are still being drawn. | `QUESTION.format()`, `_schema()`, `asyncio.Semaphore()`, `Seen()`, `aclosing()`, `_each()`, … |
| [`find_parts.ask`](../backend/app/ai/find_parts.py#L182) | — | `map()`, `llm.complete_json()`, `Text()`, `_content()`, `log.warning()`, `log.exception()`, … |
| [`find_parts.check`](../backend/app/ai/find_parts.py#L280) | — | `_check_boundary()` |
| [`find_parts.zoom`](../backend/app/ai/find_parts.py#L284) | — | `_look_closer()` |
| [`read_empty`](../backend/app/ai/find_parts.py#L328) | Read the pages that were left without notes (the connection was lost while they were read) once more, and put what they say into `notes`. | `asyncio.Semaphore()`, `asyncio.gather()`, `again()` |
| [`read_empty.again`](../backend/app/ai/find_parts.py#L335) | — | `picture()`, `Page()`, `_look_closer()` |
| [`_look_closer`](../backend/app/ai/find_parts.py#L351) | A hard-to-read page again, in two halves at more detail: new notes and a new answer to "readable". | `_closer()`, `turned()` |
| [`_closer`](../backend/app/ai/find_parts.py#L370) | — | `Text()`, `ZOOM.format()`, `Image()`, `halves()`, `_object()`, `llm.complete_json()`, … |
| [`_check_boundary`](../backend/app/ai/find_parts.py#L396) | Ask again, giving the page before as text, where a page may wrongly start a new document: it has the same type as the page before and was called a first page, or it was called "other"… | `BOUNDARY.format()`, `notes.split()`, `llm.complete_json()`, `Text()`, `_content()`, `_object()`, … |
| [`_carry_on`](../backend/app/ai/find_parts.py#L439) | Pages that continued a joined page ("other", not a first page) join with it. | — |
| [`_label_set_aside`](../backend/app/ai/find_parts.py#L450) | Labels for the pages not sent: a blank page is a separator (it ends a document, as the AI's own "blank" label does); a copy gets its original's label and notes. | — |
| [`type_list`](../backend/app/ai/find_parts.py#L474) | Every type a bidder's document can have, with words the AI understands. | — |

## ai/llm.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`LLMClient.complete_json`](../backend/app/ai/llm.py#L69) | — | — |
| [`LLMClient.transcribe`](../backend/app/ai/llm.py#L79) | — | — |
| [`OpenAIClient.__init__`](../backend/app/ai/llm.py#L85) | `flex`: ask for OpenAI's flex tier (about half the price, slower), for work nobody waits for. | `get_settings()`, `LLMError()`, `AsyncOpenAI()`, `s.openai_api_key.get_secret_value()`, `self._client.with_options()` |
| [`OpenAIClient.complete_json`](../backend/app/ai/llm.py#L105) | — | `base64.b64encode()`, `model.startswith()`, `time.perf_counter()`, `self._flex.chat.completions.create()`, `log.warning()`, `self._client.chat.completions.create()`, … |
| [`OpenAIClient.transcribe`](../backend/app/ai/llm.py#L190) | Speech to text. `prompt` lists words to expect (e.g. "EMD, B-1, lakh"), which helps the model spell tender terms right. | `get_settings()`, `time.perf_counter()`, `self._client.audio.transcriptions.create()`, `log.info()`, `Transcript()` |
| [`_unions`](../backend/app/ai/llm.py#L226) | — | `_unions()` |
| [`_fewer_nulls`](../backend/app/ai/llm.py#L235) | The shape with "text or null" made plain text ("" = nothing) and "page or null" made a plain page number (0 = no page: pages count from 1), and where those were, with the stand-in:… | `walk()` |
| [`_fewer_nulls.walk`](../backend/app/ai/llm.py#L247) | — | `walk()` |
| [`_nulls_back`](../backend/app/ai/llm.py#L271) | — | `_nulls_back()`, `type()` |
| [`_claude_image`](../backend/app/ai/llm.py#L287) | — | `base64.b64encode()`, `io.BytesIO()`, `PILImage.open()`, `buffer.getvalue()` |
| [`AnthropicClient.__init__`](../backend/app/ai/llm.py#L311) | — | `get_settings()`, `s.anthropic_api_key.get_secret_value()`, `anthropic.AsyncAnthropic()`, `LLMError()` |
| [`AnthropicClient.complete_json`](../backend/app/ai/llm.py#L337) | — | `_claude_image()`, `_unions()`, `_fewer_nulls()`, `time.perf_counter()`, `model.startswith()`, `self._client.beta.messages.create()`, … |
| [`AnthropicClient.transcribe`](../backend/app/ai/llm.py#L427) | — | `get_settings()`, `LLMError()`, `OpenAIClient()` |
| [`FakeLLM.complete_json`](../backend/app/ai/llm.py#L443) | — | `LLMError()`, `LLMResult()` |
| [`FakeLLM.transcribe`](../backend/app/ai/llm.py#L459) | — | `LLMError()`, `Transcript()` |
| [`get_llm`](../backend/app/ai/llm.py#L468) | The configured client, or None when AI is disabled (or its key is missing). | `get_settings()`, `_or_none()`, `FakeLLM()` |
| [`_or_none`](../backend/app/ai/llm.py#L480) | A missing key turns the AI off (logged) instead of failing every page that asks for it. | `make()`, `log.error()` |
| [`bidder_ai_allowed`](../backend/app/ai/llm.py#L489) | — | `get_settings()` |
| [`get_background_llm`](../backend/app/ai/llm.py#L493) | The client for background jobs: like get_llm(), on the cheaper flex tier if allowed (OpenAI only). (Not a FastAPI dependency: requests an officer waits for use get_llm().) | `get_settings()`, `_or_none()`, `get_llm()` |
| [`make_client`](../backend/app/ai/llm.py#L502) | A client for the configured outside provider, for the quality tests (flex: OpenAI only). | `get_settings()`, `OpenAIClient()`, `AnthropicClient()`, `LLMError()` |
| [`get_bidder_llm`](../backend/app/ai/llm.py#L512) | The client for anything that comes from a bidder; None unless that is switched on too. | `bidder_ai_allowed()`, `get_llm()` |

## ai/match.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`documents_of`](../backend/app/ai/match.py#L91) | page -> the document of more than one page it belongs to, as find_parts found them. | `dict.fromkeys()` |
| [`_letters`](../backend/app/ai/match.py#L120) | — | `text.casefold()`, `ch.isalnum()` |
| [`_proves`](../backend/app/ai/match.py#L124) | Are these words in the notes? | `_letters()`, `re.findall()`, `re.sub()`, `SequenceMatcher()` |
| [`_schema`](../backend/app/ai/match.py#L139) | — | `_object()` |
| [`_recognised`](../backend/app/ai/match.py#L153) | Words copied from the picture of a page, against notes that retell the page: every figure must be in the notes, and most of the longer words. | `re.sub()`, `re.findall()`, `w.isdigit()` |
| [`checked`](../backend/app/ai/match.py#L164) | The answer, with its pages looked up and its words compared. | `re.sub()`, `dict.fromkeys()`, `_proves()`, `_recognised()`, `places.sort()`, `wrong_comparison()`, … |
| [`match_requirements`](../backend/app/ai/match.py#L219) | Ask in batches of PER_CALL requirements. | `Matching()`, `_schema()`, `asyncio.Semaphore()`, `ask()`, `asyncio.gather()` |
| [`match_requirements.ask`](../backend/app/ai/match.py#L248) | — | `Text()`, `progress()`, `llm.complete_json()`, `log.warning()`, `log.exception()`, `asyncio.gather()`, … |

## ai/nit_criteria.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_nullable`](../backend/app/ai/nit_criteria.py#L26) | — | — |
| [`_object`](../backend/app/ai/nit_criteria.py#L30) | — | — |
| [`_fact`](../backend/app/ai/nit_criteria.py#L39) | — | `_object()`, `_nullable()` |
| [`_param_schema`](../backend/app/ai/nit_criteria.py#L59) | — | `_object()`, `_nullable()` |
| [`nit_schema`](../backend/app/ai/nit_criteria.py#L69) | — | `_object()`, `_nullable()`, `_param_schema()`, `_fact()` |
| [`_question`](../backend/app/ai/nit_criteria.py#L109) | — | — |
| [`read_nit`](../backend/app/ai/nit_criteria.py#L128) | Returns (answer, usage). | `llm.complete_json()`, `Text()`, `_question()`, `_content()`, `nit_schema()` |
| [`plan_criteria`](../backend/app/ai/nit_criteria.py#L166) | — | `Plan()`, `template.params_for()`, `normalize_class()`, `validate_params()`, `PlannedCriterion()`, `_compare_tender()` |
| [`_compare_tender`](../backend/app/ai/nit_criteria.py#L243) | Where the NIT and the tender record disagree. | `Decimal()`, `show()` |

## ai/page_rows.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`page_rows`](../backend/app/ai/page_rows.py#L14) | The text of these PDF pages row by row, as a person sees them. page_texts() follows the file's inner order, which can put a table's figures far from each other; here the pieces of text… | `pdfium.PdfDocument()`, `_rows()`, `pdf.close()` |
| [`_rows`](../backend/app/ai/page_rows.py#L26) | (PDFIUM_LOCK held.) | `page.get_textpage()`, `textpage.count_rects()`, `textpage.get_rect()`, `textpage.get_text_bounded()`, `pieces.sort()` |

## ai/pages.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Page.source`](../backend/app/ai/pages.py#L61) | — | — |
| [`halves`](../backend/app/ai/pages.py#L65) | The top and bottom half of a page picture, overlapping a little so no line is cut. | `PILImage.open()`, `io.BytesIO()`, `_to_png()`, `image.crop()` |
| [`turned`](../backend/app/ai/pages.py#L79) | A page picture turned upright: `turn` says which way (a key of TURNS). | `PILImage.open()`, `io.BytesIO()`, `_to_png()`, `image.rotate()` |
| [`_draw`](../backend/app/ai/pages.py#L85) | — | `page.get_size()`, `page.render()` |
| [`_to_png`](../backend/app/ai/pages.py#L91) | — | `image.convert()`, `image.thumbnail()`, `io.BytesIO()`, `image.save()`, `buffer.getvalue()` |
| [`page_picture`](../backend/app/ai/pages.py#L101) | One page as a picture, a JPEG for a person to look at; None if there is no such page. | `content_type.startswith()`, `PILImage.open()`, `io.BytesIO()`, `pdfium.PdfDocument()`, `_draw()`, `pdf.close()`, … |
| [`ink_share`](../backend/app/ai/pages.py#L123) | The share of dark pixels on a page picture, its border left out. | `PILImage.open()`, `io.BytesIO()`, `image.crop()`, `inner.histogram()` |
| [`is_blank`](../backend/app/ai/pages.py#L134) | No text at all, and (nearly) no ink. | `ink_share()` |
| [`set_aside`](../backend/app/ai/pages.py#L141) | Pages the AI need not see: page number -> None for a blank page, or the number of an earlier page with exactly the same content (the same text, or a byte-identical picture). | `Seen()`, `seen.aside()`, `seen.copy_of()` |
| [`Seen.__init__`](../backend/app/ai/pages.py#L157) | — | — |
| [`Seen.aside`](../backend/app/ai/pages.py#L160) | Is this page blank or a copy of an earlier one? (Remembers it if not.) | `is_blank()`, `self._first.setdefault()` |
| [`Seen.copy_of`](../backend/app/ai/pages.py#L166) | The earlier page this one copies; None for a blank page. | `is_blank()` |
| [`_scanned`](../backend/app/ai/pages.py#L171) | Is there a picture covering at least half the page? | `page.get_size()`, `page.get_objects()`, `picture.get_bounds()` |
| [`_has_pictures`](../backend/app/ai/pages.py#L182) | Does a typed page show a picture bigger than a line or a dot? (PDFIUM_LOCK held.) | `page.get_size()`, `page.get_objects()`, `picture.get_bounds()` |
| [`is_garbled`](../backend/app/ai/pages.py#L192) | Old Marathi fonts, and some PDF makers, leave accented letters where Marathi was. | — |
| [`page_texts`](../backend/app/ai/pages.py#L198) | The text layer of PDF pages first..last ("" for a scan), without drawing any: cheap. | `pdfium.PdfDocument()`, `pdf.close()` |
| [`choose_pages`](../backend/app/ai/pages.py#L212) | At most `limit` of the pages in `texts` to read for a document's facts: all of them if they fit; else the first (heading, holder) and the last (signature, date), then the pages with… | `re.compile()`, `re.escape()` |
| [`choose_pages.found`](../backend/app/ai/pages.py#L221) | — | `pattern.search()` |
| [`pages_to_read`](../backend/app/ai/pages.py#L229) | For a PDF document on pages first..last longer than `limit`, the pages to read for its facts (choose_pages), judged by the file's page notes (`documents.page_notes["pages"]`, which… | `page_texts()`, `choose_pages()` |
| [`read_pages`](../backend/app/ai/pages.py#L249) | Pages first..last of a PDF (or the one page of a picture), at most `max_pages`; with `only`, just those page numbers among them. | `_pages()` |
| [`_pages`](../backend/app/ai/pages.py#L267) | read_pages() one page at a time. | `content_type.startswith()`, `Page()`, `_to_png()`, `PILImage.open()`, `io.BytesIO()`, `pdfium.PdfDocument()`, … |
| [`stream_pages`](../backend/app/ai/pages.py#L310) | read_pages(), each page handed on as soon as it is drawn: the AI can start on the first pages while a long scan is still being drawn (one thread draws; pdfium allows no more). | `asyncio.get_running_loop()`, `asyncio.Queue()`, `threading.Event()`, `loop.run_in_executor()`, `stop.set()` |
| [`stream_pages.draw`](../backend/app/ai/pages.py#L325) | — | `_pages()`, `stop.is_set()`, `loop.call_soon_threadsafe()` |

## ai/paper_facts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_amount`](../backend/app/ai/paper_facts.py#L64) | Rupees as they are typed: 14,000.00 is 14000. | `labelled._amount()`, `value.to_integral_value()`, `value.quantize()`, `Decimal()` |
| [`_quote`](../backend/app/ai/paper_facts.py#L72) | — | — |
| [`_reference`](../backend/app/ai/paper_facts.py#L87) | — | `re.search()`, `found.groups()`, `re.sub()` |
| [`_title`](../backend/app/ai/paper_facts.py#L123) | The name of work after its label, or after the estimate number in the notice's table. | `re.finditer()`, `re.sub()`, `_NOT_A_NAME.search()` |
| [`_table_rows`](../backend/app/ai/paper_facts.py#L171) | The works in the notice's table. | `_ROW.search()`, `found.end()`, `_amount()`, `labelled.plausible_emd()`, `_months()`, `_Row()` |
| [`_cost`](../backend/app/ai/paper_facts.py#L195) | — | `re.finditer()`, `_amount()`, `re.search()` |
| [`_emd`](../backend/app/ai/paper_facts.py#L213) | — | `re.finditer()`, `_amount()`, `found.end()`, `labelled.plausible_emd()` |
| [`_completion`](../backend/app/ai/paper_facts.py#L229) | — | `re.search()`, `_months()` |
| [`_bid_end`](../backend/app/ai/paper_facts.py#L243) | — | `re.finditer()`, `_moment()`, `found.groups()` |
| [`_Text.__init__`](../backend/app/ai/paper_facts.py#L269) | — | `_clean()` |
| [`_Text.place`](../backend/app/ai/paper_facts.py#L279) | — | `reversed()` |
| [`_Text.find`](../backend/app/ai/paper_facts.py#L283) | Where these words are, whatever their spaces ("a ... b": the last piece counts). | `_letters()`, `words.split()` |
| [`_letters`](../backend/app/ai/paper_facts.py#L294) | — | `text.casefold()`, `ch.isalnum()` |
| [`read_paper_facts`](../backend/app/ai/paper_facts.py#L298) | The tender's details from the pages of its papers (notice first, then DTP, then BOQ). | `PaperFacts()`, `_Text()`, `_table_rows()`, `keep()`, `by_label()`, `_add_other_wordings()` |
| [`read_paper_facts.keep`](../backend/app/ai/paper_facts.py#L302) | — | `_quote()`, `source.place()`, `match.start()` |
| [`read_paper_facts.cost`](../backend/app/ai/paper_facts.py#L309) | — | `Decimal()` |
| [`read_paper_facts.by_label`](../backend/app/ai/paper_facts.py#L322) | — | `_Text()`, `PaperPage()`, `keep()`, `_reference()`, `_title()`, `_cost()`, … |
| [`_add_other_wordings`](../backend/app/ai/paper_facts.py#L342) | What the patterns for other offices' papers find, where nothing was found yet. | `labelled.read_tender_facts()`, `Decimal()`, `other.values.pop()`, `_Text()`, `_NOT_A_NAME.search()`, `_amount()`, … |
| [`locate`](../backend/app/ai/paper_facts.py#L363) | Note the page of a value whose words are known (from other patterns, or the AI). | `_Text()`, `text.find()` |
| [`is_notice_page`](../backend/app/ai/paper_facts.py#L401) | — | `_NOTICE_HEAD.search()`, `_NOTICE_BODY.search()`, `_COST.search()` |
| [`paper_kinds`](../backend/app/ai/paper_facts.py#L405) | Which of KINDS a PDF contains, from its pages' text; one PDF can hold all three. | `_clean()`, `is_notice_page()`, `p.search()`, `_DTP_TITLE.search()`, `_BOQ.search()`, `pattern.search()` |
| [`likely_kinds`](../backend/app/ai/paper_facts.py#L422) | For a PDF whose text and name say nothing: a few pages are a notice, many a tender document, which usually has the notice inside. | — |

## ai/second_look.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`second_look`](../backend/app/ai/second_look.py#L42) | Improve `matching` in place; the number of answers that changed. | `match_requirements()`, `log.exception()`, `_count()`, `asyncio.Semaphore()`, `asyncio.gather()`, `look()`, … |
| [`second_look.look`](../backend/app/ai/second_look.py#L71) | — | `_shown()`, `asyncio.gather()`, `picture()`, `Text()`, `LOOK.format()`, `Image()`, … |
| [`_shown`](../backend/app/ai/second_look.py#L115) | The pages the answer named, and the first and last page of the document its best page is in: that is where a paper says what it is, and where it is signed. | — |
| [`_count`](../backend/app/ai/second_look.py#L132) | — | — |

## ai/similar_work.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_value`](../backend/app/ai/similar_work.py#L40) | — | — |
| [`judge`](../backend/app/ai/similar_work.py#L45) | — | `llm.complete_json()`, `Text()` |
| [`judge_similar_works`](../backend/app/ai/similar_work.py#L63) | Ask the AI about every work certificate not judged yet for this definition. | `definitions.pop()`, `facts.of_type()`, `_value()`, `asyncio.Semaphore()`, `asyncio.gather()`, `one()`, …. Flushes database writes. |
| [`judge_similar_works.one`](../backend/app/ai/similar_work.py#L93) | — | `judge()`, `log.exception()` |

## ai/tender_details.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_schema`](../backend/app/ai/tender_details.py#L43) | — | `_object()` |
| [`_squeezed`](../backend/app/ai/tender_details.py#L48) | — | `text.casefold()`, `ch.isalnum()` |
| [`_numbers`](../backend/app/ai/tender_details.py#L52) | Every figure in the words, also as lakh and crore: '58.5 lakh' -> 58.5 and 5850000. | `re.findall()`, `Decimal()` |
| [`_checked`](../backend/app/ai/tender_details.py#L63) | The value in the shape tender_facts gives it, or None if its words do not prove it. | `_squeezed()`, `value.split()`, `Decimal()`, `_numbers()`, `plausible_emd()` |
| [`fill_missing`](../backend/app/ai/tender_details.py#L89) | Add to `facts` what the AI finds and code can check. | `_squeezed()`, `asyncio.wait_for()`, `llm.complete_json()`, `Text()`, `_schema()`, `log.exception()`, … |

## ai/tender_facts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_clean`](../backend/app/ai/tender_facts.py#L57) | — | `re.sub()` |
| [`_amount`](../backend/app/ai/tender_facts.py#L62) | — | `Decimal()` |
| [`_quote`](../backend/app/ai/tender_facts.py#L70) | — | `match.start()`, `match.end()` |
| [`_moment`](../backend/app/ai/tender_facts.py#L74) | — | `datetime()`, `when.date()` |
| [`_reference`](../backend/app/ai/tender_facts.py#L90) | — | `re.search()`, `re.sub()`, `_quote()` |
| [`_title`](../backend/app/ai/tender_facts.py#L104) | — | `re.search()`, `re.sub()`, `_quote()` |
| [`_cost`](../backend/app/ai/tender_facts.py#L116) | — | `re.finditer()`, `_amount()`, `_quote()`, `_cost_in_table()`, `re.search()` |
| [`_cost_in_table`](../backend/app/ai/tender_facts.py#L137) | The cost under a column heading ("Approximate value of work in Rs."): the headings of the other columns and the name of work stand in between. | `re.finditer()`, `found.end()`, `re.search()`, `_amount()` |
| [`_after_cost`](../backend/app/ai/tender_facts.py#L157) | The notice's table row: estimated cost, then earnest money, security deposit, period. | `format()`, `cost.to_integral_value()`, `re.finditer()` |
| [`plausible_emd`](../backend/app/ai/tender_facts.py#L165) | 0.1% to 5% of the cost. "Earnest money. 25. | — |
| [`_emd`](../backend/app/ai/tender_facts.py#L170) | — | `re.finditer()`, `_amount()`, `plausible_emd()`, `_quote()`, `_after_cost()`, `re.match()` |
| [`_months`](../backend/app/ai/tender_facts.py#L189) | — | `unit.startswith()` |
| [`_period`](../backend/app/ai/tender_facts.py#L198) | The completion period as printed: 300, "Days", and its words. | `re.search()`, `_quote()`, `_after_cost()` |
| [`_completion`](../backend/app/ai/tender_facts.py#L215) | — | `_period()`, `_months()` |
| [`completion_days`](../backend/app/ai/tender_facts.py#L222) | The completion period, if the papers give it in days. | `_period()` |
| [`bid_end`](../backend/app/ai/tender_facts.py#L230) | — | `re.search()`, `_moment()`, `found.groups()`, `_quote()`, `re.finditer()`, `period.start()` |
| [`read_tender_facts`](../backend/app/ai/tender_facts.py#L255) | The tender's details from the text of its papers (notice first, then DTP, then BOQ). | `_clean()`, `TenderFacts()`, `keep()`, `_reference()`, `_title()`, `_cost()`, … |
| [`read_tender_facts.keep`](../backend/app/ai/tender_facts.py#L260) | — | — |

## ai/tender_intake.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`intake_schema`](../backend/app/ai/tender_intake.py#L63) | — | `_readable()` |
| [`_readable`](../backend/app/ai/tender_intake.py#L99) | Fields the AI may read from text: single values only, not an items table. | — |
| [`_field_list`](../backend/app/ai/tender_intake.py#L104) | — | `_readable()` |
| [`_norm`](../backend/app/ai/tender_intake.py#L113) | — | `re.sub()` |
| [`amount_from_words`](../backend/app/ai/tender_intake.py#L121) | What code itself reads as the amount in the quoted words, or None if it can't tell. "Rs. 35,00,604/-" -> 3500604; "35 lakh" -> 3500000; "1.25 crore" -> 12500000. | `re.findall()`, `Decimal()` |
| [`read_tender_details`](../backend/app/ai/tender_intake.py#L136) | — | `_field_list()`, `llm.complete_json()`, `Text()`, `intake_schema()`, `get_settings()`, `_norm()`, … |
| [`read_tender_details.drop`](../backend/app/ai/tender_intake.py#L163) | — | — |

## ai/tender_requirements.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_question`](../backend/app/ai/tender_requirements.py#L174) | — | — |
| [`_requirement_schema`](../backend/app/ai/tender_requirements.py#L179) | — | `_object()`, `_nullable()` |
| [`Found.place`](../backend/app/ai/tender_requirements.py#L232) | — | — |
| [`Reading.count`](../backend/app/ai/tender_requirements.py#L254) | — | — |
| [`_letters`](../backend/app/ai/tender_requirements.py#L264) | Only letters, marks and digits: spacing, line breaks and punctuation never matter. | `unicodedata.normalize()`, `unicodedata.category()` |
| [`locate`](../backend/app/ai/tender_requirements.py#L270) | (page, checked) where the quote is, or None if it is on none of the pages. | `_letters()` |
| [`_stated`](../backend/app/ai/tender_requirements.py#L289) | Is this figure written in the text? 17000 matches "Rs. 17,000/-" but not "170000". | `re.sub()`, `unicodedata.normalize()`, `re.findall()` |
| [`_params`](../backend/app/ai/tender_requirements.py#L295) | The figures that belong to this kind, are valid, and are really on the page. | `normalize_class()`, `_letters()`, `DEFINES.search()`, `_stated()`, `validate_params()` |
| [`_checked`](../backend/app/ai/tender_requirements.py#L324) | — | `locate()`, `re.search()`, `_params()`, `validate_params()`, `CONDITION.search()`, `Found()` |
| [`_aside`](../backend/app/ai/tender_requirements.py#L368) | — | — |
| [`_note_denial`](../backend/app/ai/tender_requirements.py#L378) | — | `locate()` |
| [`_refuse_exemption`](../backend/app/ai/tender_requirements.py#L394) | "Exemption certificates are not accepted" answers a question the officer is asked. | — |
| [`_without_repeats`](../backend/app/ai/tender_requirements.py#L409) | Pages read twice because of the overlap give the same entry twice. | `_letters()` |
| [`_batches`](../backend/app/ai/tender_requirements.py#L424) | — | — |
| [`read_requirements`](../backend/app/ai/tender_requirements.py#L429) | — | `Reading()`, `_batches()`, `asyncio.Semaphore()`, `_requirement_schema()`, `_question()`, `asyncio.gather()`, … |
| [`read_requirements.ask`](../backend/app/ai/tender_requirements.py#L443) | The answer for these pages. | `Text()`, `_content()`, `llm.complete_json()`, `log.warning()`, `log.exception()`, `asyncio.gather()`, … |
| [`_group`](../backend/app/ai/tender_requirements.py#L510) | — | `llm.complete_json()`, `Text()`, `log.exception()`, `reading.count()`, `_plain()`, `_usable_groups()` |
| [`_plain`](../backend/app/ai/tender_requirements.py#L545) | — | — |
| [`_usable_groups`](../backend/app/ai/tender_requirements.py#L549) | Each number once; anything the AI left out stays as its own group. | `dict.fromkeys()` |
| [`_general`](../backend/app/ai/tender_requirements.py#L561) | Is it only in the general conditions? | — |
| [`_general.general`](../backend/app/ai/tender_requirements.py#L572) | — | — |
| [`_suggest`](../backend/app/ai/tender_requirements.py#L578) | — | `_aside()`, `_plain()`, `by_kind.setdefault()`, `Counter()`, `_general()`, `_suggestion()`, … |
| [`_suggestion`](../backend/app/ai/tender_requirements.py#L632) | — | `params.setdefault()`, `main.place()`, `f.place()` |

## ai/usage.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`step_of`](../backend/app/ai/usage.py#L62) | — | `schema_name.startswith()` |
| [`price`](../backend/app/ai/usage.py#L70) | Estimated USD for one model's tokens; None for a model without a price. | `model.endswith()`, `model.removesuffix()`, `model.startswith()` |
| [`Tokens.add`](../backend/app/ai/usage.py#L96) | — | — |
| [`Tokens.as_json`](../backend/app/ai/usage.py#L104) | — | — |
| [`UsageMeter.complete_json`](../backend/app/ai/usage.py#L125) | — | `time.perf_counter()`, `self.inner.complete_json()`, `step_of()`, `self.steps.setdefault()`, `Tokens()`, `self.models.setdefault()`, … |
| [`UsageMeter.transcribe`](../backend/app/ai/usage.py#L146) | — | `self.inner.transcribe()` |
| [`UsageMeter.calls`](../backend/app/ai/usage.py#L153) | — | — |
| [`UsageMeter.summary`](../backend/app/ai/usage.py#L156) | The totals as kept in `jobs.result["ai_usage"]`. | `Tokens()`, `tokens.as_json()`, `setattr()`, `total.as_json()`, `t.as_json()`, `mt.as_json()` |
| [`add_usage`](../backend/app/ai/usage.py#L181) | Add one usage summary (or step) to another, per-model tokens included. | `_add()`, `into.setdefault()`, `models.setdefault()` |
| [`_add`](../backend/app/ai/usage.py#L189) | — | — |
| [`estimate`](../backend/app/ai/usage.py#L196) | Estimated USD of an `ai_usage` summary or one of its steps, from the per-model tokens; None if a model has no price (or there is no per-model part). | `price()` |

## ai/usage_report.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`add_up`](../backend/app/ai/usage_report.py#L31) | (job kind, ai_usage, tender) rows -> totals overall, per kind, per step, per tender. | `defaultdict()`, `add_usage()` |
| [`_tender_of_jobs`](../backend/app/ai/usage_report.py#L49) | Each job's tender reference, from what its payload names: a tender, a bid or a file. | `pairs()`, `select()`, `Bid.id.in_()`, `ids()`, `Document.id.in_()`, `Tender.id.in_()`, … |
| [`_tender_of_jobs.ids`](../backend/app/ai/usage_report.py#L52) | — | `uuid.UUID()` |
| [`_tender_of_jobs.pairs`](../backend/app/ai/usage_report.py#L55) | — | `session.execute()` |
| [`collect`](../backend/app/ai/usage_report.py#L78) | — | `select()`, `Job.result.has_key()`, `session.scalars()`, `_tender_of_jobs()`, `add_up()` |
| [`_usd`](../backend/app/ai/usage_report.py#L86) | — | `estimate()` |
| [`_row`](../backend/app/ai/usage_report.py#L91) | — | `_usd()` |
| [`report`](../backend/app/ai/usage_report.py#L101) | — | `_row()` |
| [`_main`](../backend/app/ai/usage_report.py#L120) | — | `datetime.now()`, `timedelta()`, `get_session_factory()`, `collect()`, `dispose_engine()`, `print()`, … |
| [`main`](../backend/app/ai/usage_report.py#L130) | — | `sys.stdout.reconfigure()`, `argparse.ArgumentParser()`, `parser.add_argument()`, `parser.parse_args()`, `asyncio.run()`, `_main()` |

## api/deps.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`get_current_user`](../backend/app/api/deps.py#L34) | — | `decode_access_token()` |
| [`require_roles`](../backend/app/api/deps.py#L52) | Builds a dependency that lets only the given roles through. | — |
| [`require_roles.check`](../backend/app/api/deps.py#L55) | — | `HTTPException()` |

## api/routes/auth.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_wait_before_retry`](../backend/app/api/routes/auth.py#L30) | Seconds this email must wait before another try; 0 if it may try now. | `datetime.now()`, `select()`, `func.max()`, `session.scalars()`, `func.coalesce()`, `AuditLog.created_at.desc()` |
| [`login`](../backend/app/api/routes/auth.py#L64) | `POST /api/v1/auth/login` | `session.execute()`, `select()`, `func.pg_advisory_xact_lock()`, `func.hashtext()`, `_wait_before_retry()`, `HTTPException()`, …. Commits a database transaction, records an audit entry. |
| [`me`](../backend/app/api/routes/auth.py#L104) | `GET /api/v1/auth/me` | `MeRead.model_validate()` |

## api/routes/bidder.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_company_id`](../backend/app/api/routes/bidder.py#L84) | — | `HTTPException()` |
| [`_published`](../backend/app/api/routes/bidder.py#L92) | — | `HTTPException()` |
| [`_my_precheck`](../backend/app/api/routes/bidder.py#L99) | — | `_company_id()`, `HTTPException()` |
| [`_view`](../backend/app/api/routes/bidder.py#L107) | — | `session.scalars()`, `select()`, `PrecheckRead()` |
| [`my_company`](../backend/app/api/routes/bidder.py#L136) | `GET /api/v1/bidder/company` | `_company_id()` |
| [`register_company`](../backend/app/api/routes/bidder.py#L143) | `POST /api/v1/bidder/company` | `HTTPException()`, `session.scalar()`, `select()`, `Company()`, `body.model_dump()`, `session.flush()`, …. Commits a database transaction, flushes database writes, records an audit entry. |
| [`published_tenders`](../backend/app/api/routes/bidder.py#L176) | `GET /api/v1/bidder/tenders` | `select()`, `query.where()`, `session.scalars()`, `query.order_by()` |
| [`published_tender`](../backend/app/api/routes/bidder.py#L186) | `GET /api/v1/bidder/tenders/{tender_id}` | `_published()`, `tender_criteria()`, `tender_facts()`, `BidderCriterion()`, `BidderTenderDetail()`, `BidderTender.model_validate()` |
| [`start_precheck`](../backend/app/api/routes/bidder.py#L218) | `POST /api/v1/bidder/tenders/{tender_id}/prechecks` | `_published()`, `Precheck()`, `_company_id()`, `session.commit()`, `_view()`. Commits a database transaction. |
| [`my_prechecks`](../backend/app/api/routes/bidder.py#L227) | `GET /api/v1/bidder/prechecks` | `session.scalars()`, `select()`, `_company_id()`, `Precheck.created_at.desc()`, `_view()` |
| [`get_precheck`](../backend/app/api/routes/bidder.py#L237) | `GET /api/v1/bidder/prechecks/{precheck_id}` | `_view()`, `_my_precheck()` |
| [`upload_precheck_document`](../backend/app/api/routes/bidder.py#L246) | `POST /api/v1/bidder/prechecks/{precheck_id}/documents` | `_my_precheck()`, `_published()`, `store_upload()` |
| [`delete_precheck_document`](../backend/app/api/routes/bidder.py#L273) | `DELETE /api/v1/bidder/prechecks/{precheck_id}/documents/{document_id}` | `_my_precheck()`, `HTTPException()`, `session.delete()`, `session.commit()`, `asyncio.to_thread()`. Commits a database transaction. |
| [`run`](../backend/app/api/routes/bidder.py#L291) | `POST /api/v1/bidder/prechecks/{precheck_id}/run` | `_my_precheck()`, `_published()`, `run_precheck()`, `session.commit()`, `_view()`. Commits a database transaction. |

## api/routes/criteria.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`to_read`](../backend/app/api/routes/criteria.py#L90) | — | `check.thresholds()`, `tender_facts()`, `CriterionRead()` |
| [`_ensure_editable`](../backend/app/api/routes/criteria.py#L117) | — | `HTTPException()` |
| [`_check_evidence`](../backend/app/api/routes/criteria.py#L125) | — | `load_document_types()`, `HTTPException()` |
| [`_get_criterion`](../backend/app/api/routes/criteria.py#L132) | — | `HTTPException()` |
| [`get_checklist`](../backend/app/api/routes/criteria.py#L142) | `GET /api/v1/tenders/{tender_id}/criteria/checklist` | `get_tender_for()`, `active_checklist()`, `ChecklistRead()`, `source_manifest()`, `source_documents()` |
| [`prepare_checklist`](../backend/app/api/routes/criteria.py#L161) | `POST /api/v1/tenders/{tender_id}/criteria/prepare` The draft checklist. | `get_tender_for()`, `_ensure_editable()`, `draft_criteria()`, `source_documents()`, `checklist_ahead.result()`, `suggest_clauses()`, …. Commits a database transaction. |
| [`confirm_checklist`](../backend/app/api/routes/criteria.py#L205) | `POST /api/v1/tenders/{tender_id}/criteria/confirm` | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `confirm_version()`, `session.commit()`, `ChecklistRead()`. Commits a database transaction. |
| [`_requirements`](../backend/app/api/routes/criteria.py#L223) | — | `requirements.latest_job()`, `source_documents()`, `paper_values.shown()`, `RequirementsRead()`, `draft_criteria()`, `requirements.is_running()`, … |
| [`get_requirements`](../backend/app/api/routes/criteria.py#L260) | `GET /api/v1/tenders/{tender_id}/requirements` | `get_tender_for()`, `paper_values.remember_papers()`, `_requirements()` |
| [`start_reading`](../backend/app/api/routes/criteria.py#L277) | `POST /api/v1/tenders/{tender_id}/requirements/read` The AI reads every page of the tender's DTP, notice and corrigenda, in the background. | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `HTTPException()`, `source_documents()`, `is_pending()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`add_requirements`](../backend/app/api/routes/criteria.py#L312) | `POST /api/v1/tenders/{tender_id}/requirements/add` Put the suggestions the officer ticked on the draft checklist. | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `requirements.latest_job()`, `HTTPException()`, `requirements.is_current()`, …. Commits a database transaction, flushes database writes. |
| [`list_templates`](../backend/app/api/routes/criteria.py#L356) | `GET /api/v1/criteria-templates` | `available_templates()`, `load_template()`, `TemplateInfo()` |
| [`apply_template`](../backend/app/api/routes/criteria.py#L376) | `POST /api/v1/tenders/{tender_id}/criteria/from-template` | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `load_template()`, `HTTPException()`, `draft_criteria()`, …. Commits a database transaction, flushes database writes, records an audit entry. |
| [`criteria_from_nit`](../backend/app/api/routes/criteria.py#L440) | `POST /api/v1/tenders/{tender_id}/criteria/from-nit` Start a background job: the AI reads the tender's NIT and sets the criteria from it (replacing any existing ones). 202 = accepted, follow the job. | `get_tender_for()`, `_ensure_editable()`, `HTTPException()`, `select()`, `Document.bid_id.is_()`, `query.where()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`list_criteria`](../backend/app/api/routes/criteria.py#L485) | `GET /api/v1/tenders/{tender_id}/criteria` | `get_tender_for()`, `to_read()`, `draft_criteria()` |
| [`add_criterion`](../backend/app/api/routes/criteria.py#L497) | `POST /api/v1/tenders/{tender_id}/criteria` | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `validate_params()`, `HTTPException()`, `_check_evidence()`, …. Commits a database transaction, flushes database writes, records an audit entry. |
| [`update_criterion`](../backend/app/api/routes/criteria.py#L549) | `PATCH /api/v1/tenders/{tender_id}/criteria/{criterion_id}` | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `_get_criterion()`, `body.model_dump()`, `HTTPException()`, …. Commits a database transaction, records an audit entry. |
| [`delete_criterion`](../backend/app/api/routes/criteria.py#L603) | `DELETE /api/v1/tenders/{tender_id}/criteria/{criterion_id}` | `get_tender_for()`, `lock_tender()`, `_ensure_editable()`, `_get_criterion()`, `record_audit()`, `snapshot()`, …. Commits a database transaction, records an audit entry. |

## api/routes/documents.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`get_document`](../backend/app/api/routes/documents.py#L42) | `GET /api/v1/documents/{document_id}` | `get_document_for()` |
| [`download_document`](../backend/app/api/routes/documents.py#L47) | `GET /api/v1/documents/{document_id}/download` | `get_document_for()`, `record_audit()`, `session.commit()`, `quote()`, `StreamingResponse()`, `storage.iter_chunks()`. Commits a database transaction, records an audit entry. |
| [`view_page`](../backend/app/api/routes/documents.py#L81) | `GET /api/v1/documents/{document_id}/pages/{number}` Exactly one page, counted from 1 in the uploaded file. | `get_document_for()`, `HTTPException()`, `asyncio.to_thread()`, `record_audit()`, `session.commit()`, `Response()`. Commits a database transaction, records an audit entry. |
| [`highlights`](../backend/app/api/routes/documents.py#L118) | `GET /api/v1/documents/{document_id}/highlights` The document's own title and every value the AI read from it, each with its place. | `get_document_for()`, `wanted_of()`, `asyncio.to_thread()`, `find_places()`, `HTTPException()`, `session.commit()`, …. Commits a database transaction. |
| [`highlights.boxes`](../backend/app/api/routes/documents.py#L140) | The value itself; if it is not there as such, the words it was read from. | `key.startswith()` |
| [`find`](../backend/app/api/routes/documents.py#L155) | `GET /api/v1/documents/{document_id}/find` Where these words are on one page: the sentence of the tender a requirement comes from, or the words that decided a bidder's result. `value` is the date, amount or name itself: it is… | `HTTPException()`, `get_document_for()`, `Wanted()`, `asyncio.to_thread()`, `find_places()`, `session.commit()`, …. Commits a database transaction. |
| [`get_job`](../backend/app/api/routes/documents.py#L193) | `GET /api/v1/jobs/{job_id}` Loads the job and checks whether the caller can see its associated document or tender. | `HTTPException()`, `get_document_for()`, `uuid.UUID()`, `get_tender_for()` |

## api/routes/evaluation.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_bids`](../backend/app/api/routes/evaluation.py#L105) | — | `select()`, `selectinload()`, `session.scalars()` |
| [`_clause_quote`](../backend/app/api/routes/evaluation.py#L115) | — | — |
| [`_result`](../backend/app/api/routes/evaluation.py#L121) | — | `ResultRead()`, `area_of()`, `_clause_quote()` |
| [`_with_values`](../backend/app/api/routes/evaluation.py#L150) | Put the value that was checked beside its page, and what the AI read (with its page) beside each open question. | `bid_facts()` |
| [`_bid_view`](../backend/app/api/routes/evaluation.py#L173) | — | `summarise()`, `BidEvaluation()`, `_result()` |
| [`_ai_check`](../backend/app/api/routes/evaluation.py#L194) | — | `bid_check.uploads()`, `bid_check.is_running()`, `bid_check.is_for()`, `uuid.UUID()`, `session.refresh()`, `AICheck()` |
| [`_tender_view`](../backend/app/api/routes/evaluation.py#L226) | — | `active_checklist()`, `criteria_of()`, `_bid_view()`, `results_of()`, `_bids()`, `TenderEvaluation()` |
| [`_run`](../backend/app/api/routes/evaluation.py#L242) | — | `criteria_of()`, `_bids()`, `judge_similar_works()`, `bid_facts()`, `evaluate_bid()` |
| [`_bid_under_evaluation`](../backend/app/api/routes/evaluation.py#L254) | — | `get_tender_for()`, `lock_tender()`, `active_checklist()`, `HTTPException()`, `get_bid_for()`, `session.refresh()`, … |
| [`start`](../backend/app/api/routes/evaluation.py#L282) | `POST /api/v1/tenders/{tender_id}/evaluation/start` | `get_tender_for()`, `lock_tender()`, `active_checklist()`, `HTTPException()`, `criteria_of()`, `_bids()`, …. Commits a database transaction, records an audit entry. |
| [`rerun`](../backend/app/api/routes/evaluation.py#L317) | `POST /api/v1/tenders/{tender_id}/evaluation/rerun` | `get_tender_for()`, `lock_tender()`, `active_checklist()`, `HTTPException()`, `_run()`, `record_audit()`, …. Commits a database transaction, records an audit entry. |
| [`tender_evaluation`](../backend/app/api/routes/evaluation.py#L343) | `GET /api/v1/tenders/{tender_id}/evaluation` | `_tender_view()`, `get_tender_for()` |
| [`bid_evaluation`](../backend/app/api/routes/evaluation.py#L350) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation` Builds the bid response with current criterion results, supporting values, and AI progress. | `get_bid_for()`, `session.refresh()`, `active_checklist()`, `results_of()`, `_bid_view()`, `_with_values()`, … |
| [`progress`](../backend/app/api/routes/evaluation.py#L365) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/progress` The live checklist while this bidder's files are read and checked. | `get_tender_for()`, `bid_progress()`, `get_bid_for()` |
| [`_lock_bid`](../backend/app/api/routes/evaluation.py#L373) | The tender and bid, locked, after checking the bid's files are ready to verify. | `get_tender_for()`, `lock_tender()`, `get_bid_for()`, `session.refresh()`, `HTTPException()`, `session.scalars()`, … |
| [`_verify_bid`](../backend/app/api/routes/evaluation.py#L398) | Loads the confirmed checklist, evaluates a bid, and queues the broader AI comparison when enabled. | `get_tender_for()`, `get_bid_for()`, `session.refresh()`, `require_current_checklist()`, `active_checklist()`, `criteria_of()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`confirm_and_verify`](../backend/app/api/routes/evaluation.py#L458) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation/confirm` The officer confirms the checklist they see; this bid is then verified against it. | `_lock_bid()`, `HTTPException()`, `draft_criteria()`, `shown.keys()`, `draft.keys()`, `validate_params()`, …. Commits a database transaction, records an audit entry. |
| [`run_verification`](../backend/app/api/routes/evaluation.py#L506) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation/run` Verify again with the confirmed checklist, e.g. after the officer answered a question. | `HTTPException()`, `_lock_bid()`, `_verify_bid()` |
| [`decide`](../backend/app/api/routes/evaluation.py#L528) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation/{criterion_id}` Records the officer's decision for one criterion and requires a note when the decision overrides the system. | `_bid_under_evaluation()`, `HTTPException()`, `results_of()`, `datetime.now()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |
| [`accept_all`](../backend/app/api/routes/evaluation.py#L583) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation/accept-all` Accept every clear system answer that is not decided yet. | `_bid_under_evaluation()`, `results_of()`, `datetime.now()`, `record_audit()`, `session.commit()`, `_bid_view()`. Commits a database transaction, records an audit entry. |
| [`finalize`](../backend/app/api/routes/evaluation.py#L615) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/evaluation/finalize` Checks the outstanding mandatory decisions and shortfall state, then records the technical status. | `_bid_under_evaluation()`, `results_of()`, `HTTPException()`, `summarise()`, `record_audit()`, `_bids()`, …. Commits a database transaction, records an audit entry. |

## api/routes/health.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`liveness`](../backend/app/api/routes/health.py#L32) | `GET /health` | `get_settings()`, `LivenessResponse()` |
| [`readiness`](../backend/app/api/routes/health.py#L44) | `GET /health/ready` | `health.run_all_checks()`, `ReadinessResponse()` |

## api/routes/price.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_conflict`](../backend/app/api/routes/price.py#L73) | — | `HTTPException()` |
| [`_bids`](../backend/app/api/routes/price.py#L77) | The tender's bids (not withdrawn), oldest first, with their companies. | `session.execute()`, `select()`, `rows.tuples()` |
| [`_blocker`](../backend/app/api/routes/price.py#L88) | — | — |
| [`_stale`](../backend/app/api/routes/price.py#L106) | — | `ranked_of()` |
| [`_state`](../backend/app/api/routes/price.py#L113) | Builds the PriceState response, including the rank blocker or stale ranking indicator. | `final_decisions_needing_review()`, `items_of()`, `amount()`, `PriceBidder()`, `Decimal()`, `datetime.fromisoformat()`, … |
| [`_locked`](../backend/app/api/routes/price.py#L170) | — | `get_tender_for()`, `lock_tender()` |
| [`get_price`](../backend/app/api/routes/price.py#L177) | `GET /api/v1/tenders/{tender_id}/price` | `get_tender_for()`, `_state()`, `state()`, `_bids()` |
| [`_qualified_bid`](../backend/app/api/routes/price.py#L182) | — | `HTTPException()`, `_conflict()` |
| [`upload_boq`](../backend/app/api/routes/price.py#L192) | `POST /api/v1/tenders/{tender_id}/price/bids/{bid_id}/boq` Parses a bidder's priced spreadsheet and saves the rates and calculated total. | `get_settings()`, `check_upload()`, `HTTPException()`, `file.file.read()`, `asyncio.to_thread()`, `_locked()`, …. Commits a database transaction, records an audit entry. |
| [`remove_boq`](../backend/app/api/routes/price.py#L250) | `DELETE /api/v1/tenders/{tender_id}/price/bids/{bid_id}/boq` | `_locked()`, `_bids()`, `state()`, `_conflict()`, `HTTPException()`, `saved()`, …. Commits a database transaction, records an audit entry. |
| [`rank_bids`](../backend/app/api/routes/price.py#L277) | `POST /api/v1/tenders/{tender_id}/price/rank` Checks that bids are ready for pricing, calculates ranks, and persists the ranking and bid totals. | `_locked()`, `_bids()`, `state()`, `final_decisions_needing_review()`, `_blocker()`, `_conflict()`, …. Commits a database transaction, records an audit entry. |
| [`reopen_prices`](../backend/app/api/routes/price.py#L310) | `POST /api/v1/tenders/{tender_id}/price/reopen` | `_locked()`, `_bids()`, `state()`, `price.pop()`, `_conflict()`, `saved()`, …. Commits a database transaction, records an audit entry. |
| [`comparative_statement`](../backend/app/api/routes/price.py#L342) | `POST /api/v1/tenders/{tender_id}/price/comparative` Checks ranking freshness and generates the comparison spreadsheet from the saved rates. | `_locked()`, `_bids()`, `state()`, `ranked_of()`, `_conflict()`, `final_decisions_needing_review()`, …. Commits a database transaction, records an audit entry. |

## api/routes/reports.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`make_report`](../backend/app/api/routes/reports.py#L37) | `POST /api/v1/tenders/{tender_id}/evaluation/report` Loads technical outcomes, renders the evaluation PDF, and records an audit entry. | `get_tender_for()`, `report_bids()`, `HTTPException()`, `ReportData()`, `generated_now()`, `Signatory()`, …. Commits a database transaction, records an audit entry. |

## api/routes/shortfall.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_read`](../backend/app/api/routes/shortfall.py#L93) | — | `ShortfallRead.model_validate()`, `remaining_documents()`, `DocumentRead.model_validate()` |
| [`_locked`](../backend/app/api/routes/shortfall.py#L103) | — | `get_tender_for()`, `HTTPException()`, `lock_tender()`, `get_bid_for()`, `session.refresh()`, `shortfall_of()` |
| [`_open`](../backend/app/api/routes/shortfall.py#L115) | — | `HTTPException()` |
| [`get_shortfall`](../backend/app/api/routes/shortfall.py#L122) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall` | `get_bid_for()`, `shortfall_of()`, `_read()` |
| [`preview_shortfall`](../backend/app/api/routes/shortfall.py#L131) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/preview` | `get_bid_for()`, `item.model_dump()`, `letter_for()`, `build_message()`, `get_settings()`, `message.get_body()`, … |
| [`get_items`](../backend/app/api/routes/shortfall.py#L149) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/items` What is not met or not verified now, with a reason that can go to the bidder. | `suggested_items()`, `get_bid_for()` |
| [`_letter_file`](../backend/app/api/routes/shortfall.py#L156) | — | `letter_for()`, `HTTPException()`, `datetime.now()`, `asyncio.to_thread()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |
| [`make_letter`](../backend/app/api/routes/shortfall.py#L199) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/letter` The letter for what is ticked in the popup. | `get_bid_for()`, `item.model_dump()`, `_letter_file()` |
| [`saved_letter`](../backend/app/api/routes/shortfall.py#L214) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/letter` The letter of the bid's shortfall, again. | `get_bid_for()`, `shortfall_of()`, `HTTPException()`, `_letter_file()` |
| [`raise_shortfall`](../backend/app/api/routes/shortfall.py#L230) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall` | `_locked()`, `HTTPException()`, `item.model_dump()`, `missing_names()`, `BidShortfall()`, `uuid.uuid4()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`resend_shortfall`](../backend/app/api/routes/shortfall.py#L284) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/resend` Try again after a failed email, optionally to a corrected address. | `_locked()`, `_open()`, `HTTPException()`, `new_job()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`upload_remaining`](../backend/app/api/routes/shortfall.py#L319) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/documents` A remaining document from the bidder: stored and checked like any bid file, but not read by the AI (that comes later). `item`: which document named in the email it is (its position in… | `_locked()`, `_open()`, `HTTPException()`, `_type_for()`, `get_tender_for()`, `store_upload()`, …. Commits a database transaction. |
| [`_type_for`](../backend/app/api/routes/shortfall.py#L365) | The type of an uploaded remaining document: the first evidence type of the requirement it answers, else "technical_other" (additional documents, and names typed by hand). | `uuid.UUID()` |
| [`verify_remaining`](../backend/app/api/routes/shortfall.py#L378) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/shortfall/verify` The officer has uploaded what the bidder sent. | `_locked()`, `_open()`, `remaining_documents()`, `datetime.now()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |

## api/routes/signatures.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_open`](../backend/app/api/routes/signatures.py#L65) | — | `HTTPException()` |
| [`_files`](../backend/app/api/routes/signatures.py#L70) | — | `select()`, `Document.part_of.is_()`, `Document.content_type.in_()`, `session.scalars()` |
| [`_jobs`](../backend/app/api/routes/signatures.py#L77) | The latest search of each file. | `session.scalars()`, `select()` |
| [`_read`](../backend/app/api/routes/signatures.py#L87) | — | `like_decided()`, `SignatureRead()`, `LooksLike()`, `SimilarOne()`, `similar_open()` |
| [`_list`](../backend/app/api/routes/signatures.py#L123) | — | `_jobs()`, `_files()`, `signatures_of()`, `pass_on()`, `SignatureList()`, `_read()`, …. Rolls back the transaction. |
| [`list_signatures`](../backend/app/api/routes/signatures.py#L145) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/signatures` | `_list()`, `get_bid_for()` |
| [`find`](../backend/app/api/routes/signatures.py#L152) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/signatures/find` Search every file of the bidder. | `get_bid_for()`, `_open()`, `session.refresh()`, `_files()`, `HTTPException()`, `_jobs()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`_one`](../backend/app/api/routes/signatures.py#L182) | — | `HTTPException()` |
| [`decide`](../backend/app/api/routes/signatures.py#L190) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/signatures/{signature_id}` | `get_bid_for()`, `_one()`, `signatures_of()`, `session.refresh()`, `_open()`, `HTTPException()`, …. Commits a database transaction, records an audit entry. |
| [`picture`](../backend/app/api/routes/signatures.py#L246) | `GET /api/v1/tenders/{tender_id}/bids/{bid_id}/signatures/{signature_id}/picture` | `get_bid_for()`, `_one()`, `session.refresh()`, `Response()` |

## api/routes/tender_drafts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_template`](../backend/app/api/routes/tender_drafts.py#L195) | — | `load_tender_template()`, `HTTPException()` |
| [`_draft`](../backend/app/api/routes/tender_drafts.py#L202) | — | `can_access_department()`, `HTTPException()` |
| [`_versions`](../backend/app/api/routes/tender_drafts.py#L209) | — | `session.scalars()`, `select()` |
| [`_version`](../backend/app/api/routes/tender_drafts.py#L218) | — | `session.scalar()`, `select()`, `HTTPException()` |
| [`_view`](../backend/app/api/routes/tender_drafts.py#L229) | — | `_template()`, `check_values()`, `plain_values()`, `_versions()`, `tender_of()`, `DraftRead()`, … |
| [`_ai_read`](../backend/app/api/routes/tender_drafts.py#L267) | — | `HTTPException()`, `read_tender_details()`, `_template()`, `apply_intake()` |
| [`_after_commit`](../backend/app/api/routes/tender_drafts.py#L279) | Start the tender's document jobs (their rows are saved now) and delete old previews. | `queue.enqueue()`, `asyncio.to_thread()`, `log.exception()`. Publishes a job. |
| [`_stream`](../backend/app/api/routes/tender_drafts.py#L290) | — | `StreamingResponse()`, `storage.iter_chunks()`, `quote()` |
| [`templates`](../backend/app/api/routes/tender_drafts.py#L302) | `GET /api/v1/tender-drafts/templates` | `TemplateRead()`, `TemplateField()`, `TemplateStep()`, `list_tender_templates()` |
| [`transcribe`](../backend/app/api/routes/tender_drafts.py#L322) | `POST /api/v1/tender-drafts/transcribe` Turn a recording into text. | `HTTPException()`, `get_settings()`, `audio.read()`, `llm.transcribe()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |
| [`create_draft`](../backend/app/api/routes/tender_drafts.py#L359) | `POST /api/v1/tender-drafts` | `_template()`, `HTTPException()`, `TenderDraft()`, `uuid.uuid4()`, `new_fields()`, `record_audit()`, …. Commits a database transaction, records an audit entry. |
| [`list_drafts`](../backend/app/api/routes/tender_drafts.py#L395) | `GET /api/v1/tender-drafts` | `select()`, `TenderDraft.updated_at.desc()`, `query.where()`, `_view()`, `session.scalars()` |
| [`get_draft`](../backend/app/api/routes/tender_drafts.py#L403) | `GET /api/v1/tender-drafts/{draft_id}` | `_view()`, `_draft()` |
| [`read_more`](../backend/app/api/routes/tender_drafts.py#L408) | `POST /api/v1/tender-drafts/{draft_id}/read` The AI reads (more, or corrected) text. | `_draft()`, `_ai_read()`, `session.commit()`, `session.refresh()`, `_view()`. Commits a database transaction. |
| [`update_fields`](../backend/app/api/routes/tender_drafts.py#L420) | `PATCH /api/v1/tender-drafts/{draft_id}/fields` | `_draft()`, `HTTPException()`, `_template()`, `set_fields()`, `session.commit()`, `session.refresh()`, …. Commits a database transaction. |
| [`generate_documents`](../backend/app/api/routes/tender_drafts.py#L441) | `POST /api/v1/tender-drafts/{draft_id}/generate` Validates the draft fields, builds a numbered document version, and starts any follow-up jobs after commit. | `_draft()`, `_template()`, `check_values()`, `plain_values()`, `HTTPException()`, `make_version()`, …. Commits a database transaction. |
| [`_version_view`](../backend/app/api/routes/tender_drafts.py#L466) | — | `VersionRead()` |
| [`get_version`](../backend/app/api/routes/tender_drafts.py#L489) | `GET /api/v1/tender-drafts/{draft_id}/versions/{number}` | `_draft()`, `_version()`, `_version_view()`, `_template()` |
| [`preview`](../backend/app/api/routes/tender_drafts.py#L498) | `GET /api/v1/tender-drafts/{draft_id}/versions/{number}/preview/{doc}` The watermarked preview PDF. | `_draft()`, `_template()`, `_version()`, `HTTPException()`, `asyncio.to_thread()`, `_stream()`, … |
| [`approve`](../backend/app/api/routes/tender_drafts.py#L525) | `POST /api/v1/tender-drafts/{draft_id}/versions/{number}/approve` | `HTTPException()`, `_draft()`, `_template()`, `_version()`, `approve_version()`, `session.commit()`, …. Commits a database transaction. |
| [`download`](../backend/app/api/routes/tender_drafts.py#L553) | `GET /api/v1/tender-drafts/{draft_id}/versions/{number}/download/{doc}` | `_draft()`, `_template()`, `_version()`, `HTTPException()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |
| [`history`](../backend/app/api/routes/tender_drafts.py#L575) | `GET /api/v1/tender-drafts/{draft_id}/history` | `_draft()`, `session.execute()`, `select()`, `HistoryItem()` |

## api/routes/tenders.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`create_tender`](../backend/app/api/routes/tenders.py#L119) | `POST /api/v1/tenders` | `_new_tender()`, `session.commit()`, `session.refresh()`. Commits a database transaction. |
| [`_new_tender`](../backend/app/api/routes/tenders.py#L126) | Add a tender (not committed): the officer's own department; a new reference only. | `HTTPException()`, `_check_region()`, `session.scalar()`, `select()`, `same_reference()`, `Tender()`, …. Flushes database writes, rolls back the transaction, records an audit entry. |
| [`same_reference`](../backend/app/api/routes/tenders.py#L161) | "abc/12" and "ABC/12" are the same tender. | `reference.split()` |
| [`_check_region`](../backend/app/api/routes/tenders.py#L166) | — | `region_codes()`, `HTTPException()` |
| [`_check_typed`](../backend/app/api/routes/tenders.py#L171) | What the officer typed, checked with a plain message for each kind of mistake. | `re.fullmatch()`, `HTTPException()`, `datetime.fromisoformat()` |
| [`read_tender_papers`](../backend/app/api/routes/tenders.py#L190) | `POST /api/v1/tenders/read-papers` Upload tender, first step: what each file contains and the tender's details found in them, each with the file, page and words it came from. | `asyncio.to_thread()`, `fill_missing()`, `locate()`, `_drop_misread()`, `FoundValue()`, `session.scalar()`, … |
| [`_known`](../backend/app/api/routes/tenders.py#L235) | A tender that is already there; its id only if this user may open it. | `can_access_department()` |
| [`_tender_with`](../backend/app/api/routes/tenders.py#L244) | The newest tender this user may open that was made from one of these files already (perhaps under another reference). | `select()`, `Document.bid_id.is_()`, `Document.sha256.in_()`, `Tender.created_at.desc()`, `session.scalars()`, `can_access_department()` |
| [`_drop_misread`](../backend/app/api/routes/tenders.py#L260) | A misread value must not stop the upload: the officer sees it empty and fills it in. | `Decimal()`, `datetime.now()`, `found.pop()` |
| [`_changed`](../backend/app/api/routes/tenders.py#L274) | Is what the officer sent another value than the one read from the papers? | `Decimal()`, `_closing()` |
| [`_closing`](../backend/app/api/routes/tenders.py#L285) | A date alone closes at 5 pm, the usual Mahatenders practice. | `datetime.fromisoformat()` |
| [`upload_tender`](../backend/app/api/routes/tenders.py#L292) | `POST /api/v1/tenders/upload` Upload tender: a tender from its papers (notice, DTP, BOQ: separate files or one PDF), which become its documents. | `asyncio.to_thread()`, `set_kinds()`, `document_types()`, `v.split()`, `re.fullmatch()`, `HTTPException()`, …. Commits a database transaction, records an audit entry. |
| [`list_tenders`](../backend/app/api/routes/tenders.py#L440) | `GET /api/v1/tenders` | `select()`, `Tender.created_at.desc()`, `query.where()`, `session.scalars()` |
| [`get_tender`](../backend/app/api/routes/tenders.py#L458) | `GET /api/v1/tenders/{tender_id}` Loads the tender through the department access check and returns its API representation. | `get_tender_for()` |
| [`set_tender_region`](../backend/app/api/routes/tenders.py#L463) | `PUT /api/v1/tenders/{tender_id}/region` Set or change the tender's PWD region (None clears it). | `get_tender_for()`, `_check_region()`, `record_audit()`, `session.commit()`, `session.refresh()`. Commits a database transaction, records an audit entry. |
| [`publish_tender`](../backend/app/api/routes/tenders.py#L481) | `POST /api/v1/tenders/{tender_id}/publish` Draft -> published: from now on bidders can see it and run pre-checks against it. | `get_tender_for()`, `HTTPException()`, `record_audit()`, `session.commit()`, `session.refresh()`. Commits a database transaction, records an audit entry. |
| [`create_bid`](../backend/app/api/routes/tenders.py#L505) | `POST /api/v1/tenders/{tender_id}/bids` Creates a bid after checking for duplicate bidders and official IDs, and reuses a company by PAN when it can. | `get_tender_for()`, `lock_tender()`, `session.scalar()`, `select()`, `HTTPException()`, `same_name.where()`, …. Commits a database transaction, flushes database writes, records an audit entry. |
| [`list_bids`](../backend/app/api/routes/tenders.py#L574) | `GET /api/v1/tenders/{tender_id}/bids` | `get_tender_for()`, `select()`, `selectinload()`, `session.scalars()` |
| [`identify_bid`](../backend/app/api/routes/tenders.py#L586) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/official-id` Sets an official ID on an existing bid and checks that the ID is unique within the tender. | `get_tender_for()`, `lock_tender()`, `get_bid_for()`, `session.refresh()`, `HTTPException()`, `session.scalar()`, …. Commits a database transaction, records an audit entry. |
| [`upload_tender_document`](../backend/app/api/routes/tenders.py#L644) | `POST /api/v1/tenders/{tender_id}/documents` | `get_tender_for()`, `lock_tender()`, `store_upload()` |
| [`upload_bid_document`](../backend/app/api/routes/tenders.py#L673) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/documents` Checks bid access, document type, and bid state, then calls store_upload and may queue early reading of the tender checklist. | `get_bid_for()`, `load_document_types()`, `HTTPException()`, `get_tender_for()`, `lock_tender()`, `session.refresh()`, …. Commits a database transaction, publishes a job. |
| [`review_document`](../backend/app/api/routes/tenders.py#L712) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/documents/{document_id}/facts` | `get_bid_for()`, `session.refresh()`, `HTTPException()`, `body.fields_for()`, `record_audit()`, `session.commit()`. Commits a database transaction, records an audit entry. |
| [`set_document_type`](../backend/app/api/routes/tenders.py#L758) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/documents/{document_id}/type` The officer says what kind of document a file is. | `load_document_types()`, `HTTPException()`, `get_bid_for()`, `session.refresh()`, `is_pending()`, `seen_by_officer()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`set_document_parts`](../backend/app/api/routes/tenders.py#L818) | `PUT /api/v1/tenders/{tender_id}/bids/{bid_id}/documents/{document_id}/parts` The officer says which pages of an uploaded PDF are which document. | `_merged_candidate()`, `load_document_types()`, `HTTPException()`, `part_key()`, `parts_of()`, `session.delete()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`find_document_parts`](../backend/app/api/routes/tenders.py#L888) | `POST /api/v1/tenders/{tender_id}/bids/{bid_id}/documents/{document_id}/parts/find` The AI looks for the documents in this file again, in the background. | `_merged_candidate()`, `HTTPException()`, `uuid.UUID()`, `is_running()`, `new_job()`, `record_audit()`, …. Commits a database transaction, publishes a job, records an audit entry. |
| [`_merged_candidate`](../backend/app/api/routes/tenders.py#L924) | — | `get_bid_for()`, `session.refresh()`, `HTTPException()`, `is_pending()` |
| [`delete_bid_document`](../backend/app/api/routes/tenders.py#L950) | `DELETE /api/v1/tenders/{tender_id}/bids/{bid_id}/documents/{document_id}` Remove a file uploaded by mistake, with the documents inside it. | `get_bid_for()`, `session.refresh()`, `HTTPException()`, `parts_of()`, `record_audit()`, `part_key()`, …. Commits a database transaction, records an audit entry. |
| [`list_documents`](../backend/app/api/routes/tenders.py#L999) | `GET /api/v1/tenders/{tender_id}/documents` | `get_tender_for()`, `select()`, `Document.precheck_id.is_()`, `Document.page_from.nulls_first()`, `query.where()`, `session.scalars()` |

## api/routes/users.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_snapshot`](../backend/app/api/routes/users.py#L29) | What we keep in the audit log about a user. | — |
| [`list_users`](../backend/app/api/routes/users.py#L41) | `GET /api/v1/users` | `session.scalars()`, `select()` |
| [`create_user`](../backend/app/api/routes/users.py#L46) | `POST /api/v1/users` | `session.scalar()`, `select()`, `HTTPException()`, `User()`, `hash_password()`, `session.begin_nested()`, …. Commits a database transaction, records an audit entry. |
| [`update_user`](../backend/app/api/routes/users.py#L83) | `PATCH /api/v1/users/{user_id}` | `HTTPException()`, `_snapshot()`, `body.model_dump()`, `setattr()`, `record_audit()`, `session.commit()`, …. Commits a database transaction, records an audit entry. |

## core/config.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Settings._local_mailpit`](../backend/app/core/config.py#L145) | — | — |
| [`Settings._provider_models`](../backend/app/core/config.py#L154) | — | — |
| [`Settings._refuse_weak_secrets_outside_local`](../backend/app/core/config.py#L162) | — | `self.jwt_secret_key.get_secret_value()`, `ValueError()` |
| [`Settings.database_url`](../backend/app/core/config.py#L179) | — | `self.postgres_password.get_secret_value()` |
| [`get_settings`](../backend/app/core/config.py#L188) | — | `Settings()` |

## core/db.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`get_engine`](../backend/app/core/db.py#L26) | — | `create_async_engine()`, `get_settings()` |
| [`get_session_factory`](../backend/app/core/db.py#L33) | — | `async_sessionmaker()`, `get_engine()` |
| [`get_session`](../backend/app/core/db.py#L42) | — | `get_session_factory()` |
| [`dispose_engine`](../backend/app/core/db.py#L50) | — | `_engine.dispose()` |

## core/errors.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_bad_value`](../backend/app/core/errors.py#L13) | — | `logger.warning()`, `JSONResponse()` |
| [`_unavailable`](../backend/app/core/errors.py#L23) | — | `logger.error()`, `type()`, `JSONResponse()` |
| [`add_error_handlers`](../backend/app/core/errors.py#L32) | — | `app.add_exception_handler()` |

## core/health.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_timed`](../backend/app/core/health.py#L24) | — | `get_settings()`, `time.perf_counter()`, `asyncio.wait_for()`, `check()`, `ComponentHealth()`, `type()` |
| [`check_postgres`](../backend/app/core/health.py#L42) | — | `_timed()` |
| [`check_postgres.run`](../backend/app/core/health.py#L43) | — | `get_engine()`, `conn.execute()`, `text()` |
| [`check_redis`](../backend/app/core/health.py#L50) | — | `_timed()` |
| [`check_redis.run`](../backend/app/core/health.py#L51) | — | `Redis.from_url()`, `get_settings()`, `client.ping()`, `client.aclose()` |
| [`_head_bucket`](../backend/app/core/health.py#L61) | — | `get_settings()`, `boto3.client()`, `s.s3_secret_key.get_secret_value()`, `BotoConfig()`, `client.head_bucket()` |
| [`check_storage`](../backend/app/core/health.py#L74) | — | `_timed()` |
| [`check_storage.run`](../backend/app/core/health.py#L75) | — | `asyncio.to_thread()` |
| [`run_all_checks`](../backend/app/core/health.py#L88) | — | `asyncio.gather()`, `check()`, `CHECKS.keys()` |

## core/logging.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`RequestIdFilter.filter`](../backend/app/core/logging.py#L13) | — | — |
| [`JsonFormatter.format`](../backend/app/core/logging.py#L20) | — | `datetime.fromtimestamp()`, `record.getMessage()`, `self.formatException()`, `json.dumps()` |
| [`configure_logging`](../backend/app/core/logging.py#L36) | — | `logging.StreamHandler()`, `handler.addFilter()`, `RequestIdFilter()`, `handler.setFormatter()`, `JsonFormatter()`, `logging.Formatter()`, … |

## core/middleware.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`request_context_middleware`](../backend/app/core/middleware.py#L20) | Give every request an ID (or keep the caller's) and log one line per request. | `_REQUEST_ID.fullmatch()`, `uuid.uuid4()`, `request_id_var.set()`, `time.perf_counter()`, `call_next()`, `request_id_var.reset()`, … |

## core/security.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`hash_password`](../backend/app/core/security.py#L29) | — | `_hasher.hash()` |
| [`_matches`](../backend/app/core/security.py#L33) | — | `_hasher.verify()` |
| [`verify_password`](../backend/app/core/security.py#L40) | — | `_matches()` |
| [`create_access_token`](../backend/app/core/security.py#L51) | — | `get_settings()`, `datetime.now()`, `timedelta()`, `jwt.encode()`, `settings.jwt_secret_key.get_secret_value()` |
| [`decode_access_token`](../backend/app/core/security.py#L66) | Returns the user id, or raises InvalidTokenError. | `get_settings()`, `jwt.decode()`, `settings.jwt_secret_key.get_secret_value()`, `InvalidTokenError()`, `uuid.UUID()` |

## correct_amounts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`correct_stored`](../backend/app/correct_amounts.py#L22) | Correct every saved reading in the session; the caller commits. | `session.scalars()`, `select()`, `correct_amounts()`, `record_audit()`. Records an audit entry. |
| [`main`](../backend/app/correct_amounts.py#L48) | — | `argparse.ArgumentParser()`, `parser.add_argument()`, `parser.parse_args()`, `get_session_factory()`, `correct_stored()`, `print()`, …. Commits a database transaction, rolls back the transaction. |

## criteria/areas.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`area_of`](../backend/app/criteria/areas.py#L45) | `saved`: the criterion's nit_evidence, where the AI's own choice may be kept. | `re.search()` |

## criteria/checks.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`TenderFacts.years`](../backend/app/criteria/checks.py#L34) | The completion period in years (N in the bid capacity). | `Decimal()` |
| [`TenderFacts.yearly_value`](../backend/app/criteria/checks.py#L41) | The work's value in one year: Rs. 2,62,06,204 / 300 days x 365 = Rs. 3,18,84,215. | `Decimal()` |
| [`share`](../backend/app/criteria/checks.py#L65) | percent % of amount, exact to the paisa. | `Decimal()` |
| [`years_before`](../backend/app/criteria/checks.py#L70) | — | — |
| [`_valid_until`](../backend/app/criteria/checks.py#L77) | — | `Thresholds()` |
| [`_registration`](../backend/app/criteria/checks.py#L83) | — | `_valid_until()`, `Thresholds()` |
| [`turnover_minimum`](../backend/app/criteria/checks.py#L91) | The turnover a bidder needs. | `share()` |
| [`_turnover`](../backend/app/criteria/checks.py#L99) | — | `turnover_minimum()`, `Thresholds()` |
| [`_average_turnover`](../backend/app/criteria/checks.py#L107) | — | `_turnover()` |
| [`_maximum_turnover`](../backend/app/criteria/checks.py#L111) | — | `_turnover()` |
| [`_similar_works`](../backend/app/criteria/checks.py#L115) | — | `share()`, `years_before()`, `Thresholds()` |
| [`_bid_capacity`](../backend/app/criteria/checks.py#L131) | — | `Thresholds()` |
| [`_no_limits`](../backend/app/criteria/checks.py#L141) | — | `Thresholds()` |
| [`_verified_experience`](../backend/app/criteria/checks.py#L145) | — | `share()`, `Thresholds()` |
| [`normalize_class`](../backend/app/criteria/checks.py#L246) | PWD class as a single letter: "Class A", "class-a", " A " -> "A". | — |
| [`validate_params`](../backend/app/criteria/checks.py#L252) | Problems with a criterion's parameters, as messages for the officer. [] = fine. | `normalize_class()`, `problems.extend()`, `datetime.fromisoformat()` |

## criteria/money.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`amount`](../backend/app/criteria/money.py#L22) | — | `Decimal()` |
| [`with_rupees`](../backend/app/criteria/money.py#L27) | '313.15 Lakhs' -> '313.15 Lakhs (31315000)'; 'Rs. 67,27,250' -> 'Rs. 67,27,250 (6727250)': the AI misreads lakh, crore and Indian digit grouping when it compares. | `AMOUNT.sub()` |
| [`with_rupees.plain`](../backend/app/criteria/money.py#L31) | — | `amount()`, `value.quantize()`, `Decimal()` |
| [`wrong_comparison`](../backend/app/criteria/money.py#L40) | "Rs 144213877, which is below the Rs 313.15 lakh minimum" is not true: the words of the comparison, or None if every comparison of two amounts in the text is right. | `m.start()`, `m.end()`, `amount()`, `AMOUNT.finditer()`, `_COMPARED.finditer()`, `re.search()`, … |

## criteria/rules.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`BidFacts.of_type`](../backend/app/criteria/rules.py#L57) | — | — |
| [`Reader.one`](../backend/app/criteria/rules.py#L80) | — | `bid.of_type()`, `Unclear()` |
| [`Reader.one.fits`](../backend/app/criteria/rules.py#L91) | — | `other_name()`, `self.has()` |
| [`Reader.has`](../backend/app/criteria/rules.py#L99) | — | — |
| [`Reader.value`](../backend/app/criteria/rules.py#L106) | — | `Unclear()` |
| [`Reader.date`](../backend/app/criteria/rules.py#L129) | — | `self.value()`, `date.fromisoformat()`, `Unclear()` |
| [`Reader.money`](../backend/app/criteria/rules.py#L136) | — | `self.value()`, `Decimal()`, `Unclear()` |
| [`rupees`](../backend/app/criteria/rules.py#L144) | 13454500 -> 'Rs. 1,34,54,500' (Indian digit grouping). | `amount.quantize()`, `Decimal()`, `groups.insert()` |
| [`_need_bid_end`](../backend/app/criteria/rules.py#L158) | — | `Unclear()` |
| [`_validity`](../backend/app/criteria/rules.py#L167) | — | — |
| [`_validity.check`](../backend/app/criteria/rules.py#L168) | — | `_need_bid_end()`, `r.date()`, `r.one()`, `valid_upto.isoformat()`, `bid_end.isoformat()`, `Outcome()` |
| [`pwd_registration`](../backend/app/criteria/rules.py#L183) | — | `_need_bid_end()`, `r.one()`, `r.value()`, `normalize_class()`, `r.date()`, `valid_upto.isoformat()`, … |
| [`last_financial_years`](../backend/app/criteria/rules.py#L212) | Completed Indian financial years (April-March) before the bid end date. | — |
| [`_fy_key`](../backend/app/criteria/rules.py#L221) | — | `_year_ended()`, `re.search()` |
| [`_year_ended`](../backend/app/criteria/rules.py#L228) | "2023-03-31" or "Year ended 31st March 2023" -> "2022-23". | `re.search()` |
| [`_turnover_needed`](../backend/app/criteria/rules.py#L240) | — | `turnover_minimum()`, `Unclear()` |
| [`average_turnover`](../backend/app/criteria/rules.py#L247) | — | `_need_bid_end()`, `r.one()`, `r.value()`, `Unclear()`, `Decimal()`, `_fy_key()`, … |
| [`maximum_turnover`](../backend/app/criteria/rules.py#L280) | The best year counts. | `_need_bid_end()`, `last_financial_years()`, `_turnover_needed()`, `bid.of_type()`, `Unclear()`, `r.value()`, … |
| [`similar_works`](../backend/app/criteria/rules.py#L332) | — | `_need_bid_end()`, `bid.of_type()`, `Unclear()`, `years_before()`, `share()`, `r.value()`, … |
| [`bid_capacity`](../backend/app/criteria/rules.py#L428) | — | `Unclear()`, `r.one()`, `r.money()`, `Decimal()`, `n.quantize()`, `rupees()`, … |
| [`_bidder_pan`](../backend/app/criteria/rules.py#L456) | — | `r.value()`, `r.one()` |
| [`gst_registration`](../backend/app/criteria/rules.py#L462) | — | `r.one()`, `r.value()`, `GSTIN.match()`, `Outcome()`, `_bidder_pan()` |
| [`_name_key`](../backend/app/criteria/rules.py#L489) | — | `_FORMERLY.sub()`, `re.findall()` |
| [`_former`](../backend/app/criteria/rules.py#L495) | — | `_name_key()` |
| [`same_firm`](../backend/app/criteria/rules.py#L499) | Is this the bidder? | `_name_key()`, `_former()`, `read()` |
| [`same_firm.read`](../backend/app/criteria/rules.py#L509) | — | `bid.of_type()` |
| [`other_firm`](../backend/app/criteria/rules.py#L536) | The name on the document if it is clearly not the bidder's, else None. | `other_name()` |
| [`other_name`](../backend/app/criteria/rules.py#L545) | The name if it is clearly not the bidder's, else None. | `_name_key()`, `name.split()`, `name.isascii()`, `_former()`, `bid.of_type()` |
| [`pan`](../backend/app/criteria/rules.py#L564) | — | `r.one()`, `r.value()`, `PAN.match()`, `Outcome()`, `same_firm()` |
| [`evaluate`](../backend/app/criteria/rules.py#L616) | — | `Outcome()`, `Reader()`, `rule()` |

## criteria/template.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`TemplateCriterion.rule_text`](../backend/app/criteria/template.py#L37) | — | — |
| [`CriteriaTemplate._consistent`](../backend/app/criteria/template.py#L51) | — | `ValueError()`, `load_document_types()`, `validate_params()`, `self.params_for()` |
| [`CriteriaTemplate.params_for`](../backend/app/criteria/template.py#L65) | The criterion's params plus the template defaults its check uses, so each saved criterion is complete on its own (no hidden dependency on the template later). | — |
| [`_path`](../backend/app/criteria/template.py#L73) | — | `get_settings()` |
| [`load_template`](../backend/app/criteria/template.py#L78) | — | `_path()`, `path.exists()`, `CriteriaTemplate.model_validate()`, `yaml.safe_load()`, `path.read_text()` |
| [`available_templates`](../backend/app/criteria/template.py#L85) | — | `get_settings()`, `p.stem.removeprefix()`, `folder.glob()` |

## criteria/verification.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`AskingReader.clear`](../backend/app/criteria/verification.py#L77) | — | `self.has()` |
| [`AskingReader.ask`](../backend/app/criteria/verification.py#L80) | Ask for `unusable`, and for anything else missing from this file, in one go. | `self.clear()` |
| [`AskingReader.value`](../backend/app/criteria/verification.py#L95) | — | `super()`, `self.ask()` |
| [`AskingReader.date`](../backend/app/criteria/verification.py#L102) | — | `super()`, `self.ask()` |
| [`AskingReader.money`](../backend/app/criteria/verification.py#L109) | — | `super()`, `self.ask()` |
| [`AskingReader.stop`](../backend/app/criteria/verification.py#L116) | — | `self.ask()`, `Unclear()` |
| [`_missing`](../backend/app/criteria/verification.py#L121) | — | `Outcome()` |
| [`_documents`](../backend/app/criteria/verification.py#L127) | — | `bid.of_type()`, `_missing()`, `reader.one()`, `reader.value()`, `Outcome()` |
| [`_statement`](../backend/app/criteria/verification.py#L139) | The bidder's bank statement that shows the payment of this receipt: portal receipts often print neither the payer nor the time. | `reader.clear()`, `reader.money()`, `bid.of_type()`, `Decimal()`, `same_firm()` |
| [`_payment_succeeded`](../backend/app/criteria/verification.py#L156) | — | `reader.clear()`, `reader.value()`, `reader.stop()`, `_statement()`, `same_firm()` |
| [`_for_this_tender`](../backend/app/criteria/verification.py#L187) | A receipt that clearly belongs to an older tender is for the officer to judge. | `reader.clear()`, `re.match()`, `reader.stop()`, `timedelta()`, `re.fullmatch()` |
| [`_from_portal`](../backend/app/criteria/verification.py#L208) | Is it the tender portal's own receipt? | `reader.clear()` |
| [`_paid_in_time`](../backend/app/criteria/verification.py#L218) | — | `reader.value()`, `deadline.astimezone()`, `date.fromisoformat()`, `reader.stop()`, `datetime.fromisoformat()`, `paid.utcoffset()`, … |
| [`_payment`](../backend/app/criteria/verification.py#L239) | — | `Decimal()`, `Outcome()`, `datetime.fromisoformat()`, `Unclear()`, `bid.of_type()`, `reader.clear()`, … |
| [`_is_similar`](../backend/app/criteria/verification.py#L350) | — | `reader.clear()`, `reader.value()`, `reader.stop()` |
| [`_experience`](../backend/app/criteria/verification.py#L363) | — | `bid.of_type()`, `_missing()`, `Unclear()`, `years_before()`, `reader.clear()`, `reader.value()`, … |
| [`_check`](../backend/app/criteria/verification.py#L462) | — | `AskingReader()`, `Outcome()`, `_documents()`, `_payment()`, `_experience()`, `bid.of_type()`, … |
| [`_whose`](../backend/app/criteria/verification.py#L493) | A good document of another company is not a pass: the officer looks at the name. | `other_firm()`, `Outcome()` |
| [`_with_ai`](../backend/app/criteria/verification.py#L545) | Add what the AI found when it compared the whole file with this requirement. | `NOT_IN_FILES.search()`, `NOTHING_TO_SHOW.search()`, `PARTNER_PAPER.search()`, `other_name()`, `SAYS_NOT_MET.search()`, `Outcome()`, … |
| [`verify`](../backend/app/criteria/verification.py#L623) | The rule's answer, with the AI's comparison (if there is one) added to it. `unanswered`: the AI was asked but did not answer (the connection was lost). | `_verify()`, `_whose()`, `outcome.reason.startswith()`, `_with_ai()` |
| [`_verify`](../backend/app/criteria/verification.py#L656) | — | `_check()`, `bid.of_type()`, `_missing()`, `BidFacts()` |

## jobs/check_bid.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_Watched.__init__`](../backend/app/jobs/check_bid.py#L45) | — | — |
| [`_Watched.complete_json`](../backend/app/jobs/check_bid.py#L49) | — | `self.inner.complete_json()` |
| [`_Watched.transcribe`](../backend/app/jobs/check_bid.py#L66) | — | `self.inner.transcribe()` |
| [`_notes`](../backend/app/jobs/check_bid.py#L72) | The notes of a file's pages, reading them now if that was not done before. | `ctx.session.refresh()`, `load_document_types()`, `type_list()`, `notes_key()`, `reused_notes()`, `ctx.session.commit()`, … |
| [`_fill_empty`](../backend/app/jobs/check_bid.py#L94) | A page left without notes by a lost connection is read now: what is asked for may be on it, and "not found" would be wrong. | `ctx.llm_for()`, `asyncio.to_thread()`, `read_empty()`, `ctx.session.commit()` |
| [`_fill_empty.picture`](../backend/app/jobs/check_bid.py#L103) | — | `asyncio.to_thread()` |
| [`check_bid_job`](../backend/app/jobs/check_bid.py#L113) | — | `uuid.UUID()`, `LookupError()`, `uploads()`, `ctx.llm_for()`, `_finish()`, `fingerprint()`, …. Commits a database transaction. |
| [`check_bid_job.progress`](../backend/app/jobs/check_bid.py#L183) | — | `key.startswith()`, `ctx.show()` |
| [`check_bid_job.picture`](../backend/app/jobs/check_bid.py#L207) | — | `asyncio.to_thread()` |
| [`_finish`](../backend/app/jobs/check_bid.py#L265) | — | — |

## jobs/context.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`JobContext.llm_for`](../backend/app/jobs/context.py#L30) | The AI for this file. | `bidder_ai_allowed()` |
| [`JobContext.show`](../backend/app/jobs/context.py#L35) | How far the running job is, for the officer's screen (app/services/progress.py). | `self.session.commit()` |
| [`JobContext.start_after`](../backend/app/jobs/context.py#L43) | Create the next job. | `new_job()` |

## jobs/criteria_from_nit.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`criteria_from_nit`](../backend/app/jobs/criteria_from_nit.py#L30) | — | `RuntimeError()`, `uuid.UUID()`, `LookupError()`, `load_template()`, `asyncio.to_thread()`, `hashlib.sha256()`, …. Commits a database transaction, flushes database writes, records an audit entry. |

## jobs/extract_document.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`extract_document_job`](../backend/app/jobs/extract_document.py#L24) | — | `uuid.UUID()`, `ctx.llm_for()`, `get_settings()`, `load_verified()`, `extraction_key()`, `reused_extraction()`, … |
| [`_pages_to_read`](../backend/app/jobs/extract_document.py#L90) | The pages of a long PDF document to read for its facts (pages_to_read), judged with the page notes of its file if they are current. | `ctx.session.refresh()`, `load_document_types()`, `doc_type.wanted_words()`, `asyncio.to_thread()` |
| [`_save`](../backend/app/jobs/extract_document.py#L108) | — | `correct_amounts()` |

## jobs/find_parts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`read_notes`](../backend/app/jobs/find_parts.py#L40) | Every page of the file labelled and noted by the AI, as kept in `page_notes`. | `read_stored()`, `get_settings()`, `stream_pages()`, `find_parts()`, `page_notes()` |
| [`find_parts_job`](../backend/app/jobs/find_parts.py#L58) | — | `uuid.UUID()`, `LookupError()`, `ctx.llm_for()`, `ctx.session.commit()`, `load_document_types()`, `type_list()`, …. Records an audit entry. |
| [`find_parts_job.progress`](../backend/app/jobs/find_parts.py#L75) | — | `first.setdefault()`, `ctx.show()` |

## jobs/find_signatures.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`find_signatures_after`](../backend/app/jobs/find_signatures.py#L43) | Start it for a bidder's file, unless that was done before or is going on. | `select()`, `ctx.session.scalar()`, `before.limit()`, `ctx.start_after()`. Schedules a follow-up job. |
| [`_look`](../backend/app/jobs/find_signatures.py#L66) | — | `draw_page()`, `text_words()`, `find_signatures()`, `Image.fromarray()`, `cut.thumbnail()`, `io.BytesIO()`, … |
| [`_png`](../backend/app/jobs/find_signatures.py#L88) | — | `io.BytesIO()`, `Image.fromarray()`, `out.getvalue()` |
| [`_strokes`](../backend/app/jobs/find_signatures.py#L94) | — | `Image.open()`, `io.BytesIO()`, `np.asarray()`, `image.convert()` |
| [`_overlap`](../backend/app/jobs/find_signatures.py#L99) | The same place on the page: more than 40% of the smaller box. | — |
| [`find_signatures_job`](../backend/app/jobs/find_signatures.py#L106) | — | `uuid.UUID()`, `ctx.session.refresh()`, `saved_words()`, `words.setdefault()`, `read_stored()`, `ctx.session.commit()`, … |
| [`_save`](../backend/app/jobs/find_signatures.py#L135) | Compare them with each other and with the ones known already, then save. | `session.execute()`, `select()`, `_strokes()`, `session.commit()`, `uuid.uuid4()`, `batched()`, …. Commits a database transaction, flushes database writes, rolls back the transaction. |
| [`_save.compare`](../backend/app/jobs/find_signatures.py#L152) | — | `likeness()` |

## jobs/inspect_document.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`inspect_bytes`](../backend/app/jobs/inspect_document.py#L32) | — | `content_type.startswith()`, `Image.open()`, `io.BytesIO()`, `picture.load()`, `PdfReader()`, `reader.decrypt()` |
| [`load_verified`](../backend/app/jobs/inspect_document.py#L60) | The job's document and its bytes, after checking the fingerprint still matches. | `uuid.UUID()`, `LookupError()`, `ctx.session.commit()`, `read_stored()` |
| [`read_stored`](../backend/app/jobs/inspect_document.py#L73) | — | `asyncio.to_thread()`, `hashlib.sha256()`, `StoredFileError()` |
| [`inspect_document`](../backend/app/jobs/inspect_document.py#L80) | — | `load_verified()`, `asyncio.to_thread()`, `ctx.llm_for()`, `ctx.start_after()`. Schedules a follow-up job. |

## jobs/read_checklist_values.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`read_checklist_values`](../backend/app/jobs/read_checklist_values.py#L14) | — | `uuid.UUID()`, `LookupError()`, `source_documents()`, `suggest_clauses()`, `read_notice()`, `Ahead()` |

## jobs/read_page_words.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`read_words_after`](../backend/app/jobs/read_page_words.py#L36) | Start reading this bidder's file for the marks, unless that is already going on. | `select()`, `Job.status.in_()`, `ctx.session.scalar()`, `going_on.limit()`, `ctx.start_after()`. Schedules a follow-up job. |
| [`_slow_reader`](../backend/app/jobs/read_page_words.py#L51) | RapidOCR needs much memory and processor: one file at a time in all worker processes. | `Path()`, `gettempdir()`, `AsyncFileLock()`, `page_reader.forget_models()` |
| [`_Reading.documents`](../backend/app/jobs/read_page_words.py#L75) | The file and the documents in it, as they are now. | `self.ctx.session.scalars()`, `select()`, `or_()`, `self.ctx.session.commit()` |
| [`_Reading.look`](../backend/app/jobs/read_page_words.py#L89) | — | `wanted_of()`, `asyncio.gather()`, `locate()`, `self.save()` |
| [`_Reading.save`](../backend/app/jobs/read_page_words.py#L97) | — | `save_words()`, `self.ctx.session.commit()` |
| [`read_page_words`](../backend/app/jobs/read_page_words.py#L106) | — | `uuid.UUID()`, `saved_words()`, `_Reading()`, `read_stored()`, `_read_all()`, `find_signatures_after()` |
| [`_read_all`](../backend/app/jobs/read_page_words.py#L120) | — | `time.monotonic()`, `reading.documents()`, `batched()`, `reading.look()`, `asyncio.sleep()`, `read_scans()`, … |

## jobs/read_requirements.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`read_requirements_job`](../backend/app/jobs/read_requirements.py#L33) | — | `RuntimeError()`, `uuid.UUID()`, `LookupError()`, `get_settings()`, `source_documents()`, `asyncio.to_thread()`, … |
| [`read_requirements_job.progress`](../backend/app/jobs/read_requirements.py#L71) | — | `ctx.session.commit()` |
| [`_add_boq`](../backend/app/jobs/read_requirements.py#L96) | — | `asyncio.to_thread()`, `get_settings()`, `ValueError()`, `read_boq()`, `log.exception()`, `reading.count()`, … |

## jobs/runner.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`run_job`](../backend/app/jobs/runner.py#L80) | Locks the job, dispatches to its registered handler, records the result, and publishes follow-up jobs. | `session_factory()`, `guard.scalar()`, `select()`, `func.pg_try_advisory_xact_lock()`, `_lock_key()`, `log.info()`, …. Commits a database transaction, rolls back the transaction, publishes a job. |
| [`_lock_key`](../backend/app/jobs/runner.py#L144) | Postgres locks are named by a 64-bit number. | `int.from_bytes()` |
| [`_usage`](../backend/app/jobs/runner.py#L149) | The job's AI totals, or None if it made no AI call. | `meter.summary()` |
| [`_mark_failed`](../backend/app/jobs/runner.py#L156) | — | `datetime.now()`, `uuid.UUID()`, `session.commit()`. Commits a database transaction. |

## jobs/send_shortfall_email.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`send_shortfall_email`](../backend/app/jobs/send_shortfall_email.py#L18) | — | `uuid.UUID()`, `get_settings()`, `letter_for()`, `build_message()`, `asyncio.to_thread()`, `type()`, … |

## jobs/speed_test.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`upload`](../backend/app/jobs/speed_test.py#L46) | A throwaway tender, company and bid with this file uploaded: (tender, file). | `Storage()`, `get_session_factory()`, `session.scalar()`, `select()`, `SystemExit()`, `uuid.uuid4()`, …. Commits a database transaction, flushes database writes. |
| [`family`](../backend/app/jobs/speed_test.py#L89) | The file, the documents found in it, and every job about them, as one snapshot: the labelling job's commit (documents found + reading jobs) is seen whole or not at all. | `get_session_factory()`, `session.connection()`, `session.scalars()`, `select()`, `or_()` |
| [`wait_until_read`](../backend/app/jobs/speed_test.py#L112) | — | `time.perf_counter()`, `family()`, `SystemExit()`, `sys.stdout.write()`, `sys.stdout.flush()`, `asyncio.sleep()` |
| [`split_check`](../backend/app/jobs/speed_test.py#L130) | Each test document: found as its own document, of the right type, at its page? | `true_type()`, `Path()` |
| [`report`](../backend/app/jobs/speed_test.py#L147) | — | `uploads()`, `timed()`, `add_usage()`, `get_settings()`, `by_kind()`, `split_check()`, … |
| [`remove`](../backend/app/jobs/speed_test.py#L189) | Delete these throwaway tenders: their jobs, files, bids and companies. (The audit log keeps its entries: it is insert-only by design.) | `get_session_factory()`, `session.execute()`, `select()`, `Document.tender_id.in_()`, `session.scalars()`, `Bid.tender_id.in_()`, …. Commits a database transaction. |
| [`clean`](../backend/app/jobs/speed_test.py#L211) | Remove what interrupted runs left behind. | `get_session_factory()`, `session.scalars()`, `select()`, `Tender.reference_no.like()`, `sys.stdout.write()`, `remove()`, … |
| [`run`](../backend/app/jobs/speed_test.py#L223) | — | `path.exists()`, `SystemExit()`, `json.loads()`, `path.with_suffix()`, `path.read_bytes()`, `uuid.uuid4()`, … |
| [`main`](../backend/app/jobs/speed_test.py#L240) | — | `argparse.ArgumentParser()`, `__doc__.splitlines()`, `parser.add_argument()`, `parser.parse_args()`, `asyncio.run()`, `clean()`, … |

## jobs/timing_report.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Timed.wait`](../backend/app/jobs/timing_report.py#L48) | — | — |
| [`Timed.run`](../backend/app/jobs/timing_report.py#L52) | — | — |
| [`timed`](../backend/app/jobs/timing_report.py#L58) | — | `Timed()` |
| [`by_kind`](../backend/app/jobs/timing_report.py#L71) | kind -> {"wait": [...], "run": [...]} in seconds, for finished jobs. | `defaultdict()` |
| [`uploads`](../backend/app/jobs/timing_report.py#L81) | One row per uploaded file whose reading has finished: upload -> documents ready. | `defaultdict()` |
| [`_spread`](../backend/app/jobs/timing_report.py#L124) | — | `statistics.median()` |
| [`report`](../backend/app/jobs/timing_report.py#L132) | — | `by_kind()`, `_spread()`, `uploads()` |
| [`load`](../backend/app/jobs/timing_report.py#L163) | — | `datetime.now()`, `timedelta()`, `get_session_factory()`, `session.scalars()`, `select()`, `timed()`, … |
| [`main`](../backend/app/jobs/timing_report.py#L179) | — | `argparse.ArgumentParser()`, `__doc__.splitlines()`, `parser.add_argument()`, `parser.parse_args()`, `asyncio.run()`, `load()`, … |

## main.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`lifespan`](../backend/app/main.py#L37) | — | `get_settings()`, `logger.info()`, `dispose_engine()` |
| [`create_app`](../backend/app/main.py#L45) | — | `get_settings()`, `configure_logging()`, `FastAPI()`, `app.add_middleware()`, `app.middleware()`, `add_error_handlers()`, … |
| [`create_app.root`](../backend/app/main.py#L83) | — | `RedirectResponse()` |

## models/enums.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`str_enum`](../backend/app/models/enums.py#L12) | — | `SAEnum()` |

## models/evaluation.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`CriterionResult.final_status`](../backend/app/models/evaluation.py#L60) | — | — |

## price/boq_sheet.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_cell`](../backend/app/price/boq_sheet.py#L54) | — | `value.is_integer()` |
| [`_xls_sheets`](../backend/app/price/boq_sheet.py#L60) | — | `xlrd.open_workbook()`, `_cell()`, `sheet.row_values()`, `book.sheets()` |
| [`_column`](../backend/app/price/boq_sheet.py#L68) | 'C12' -> 2 | `char.isalpha()`, `ord()`, `char.upper()` |
| [`_xlsx_sheets`](../backend/app/price/boq_sheet.py#L78) | — | `zipfile.ZipFile()`, `io.BytesIO()`, `book.namelist()`, `xml()`, `item.iter()`, `t.tag.endswith()`, … |
| [`_xlsx_sheets.xml`](../backend/app/price/boq_sheet.py#L81) | — | `book.getinfo()`, `BoqError()`, `book.read()`, `ElementTree.fromstring()` |
| [`_xlsx_value`](../backend/app/price/boq_sheet.py#L120) | — | `_cell()`, `cell.iter()`, `e.tag.endswith()`, `value.isdigit()` |
| [`sheets_of`](../backend/app/price/boq_sheet.py#L135) | — | `data.startswith()`, `_xlsx_sheets()`, `_xls_sheets()`, `BoqError()` |
| [`_decimal`](../backend/app/price/boq_sheet.py#L147) | — | `Decimal()`, `value.is_finite()` |
| [`_get`](../backend/app/price/boq_sheet.py#L158) | — | — |
| [`_find`](../backend/app/price/boq_sheet.py#L162) | — | `pattern.search()` |
| [`_heading_rows`](../backend/app/price/boq_sheet.py#L166) | The heading row and the rows under it that continue it (never an item row). | `_NUMBER.fullmatch()`, `_decimal()` |
| [`_columns`](../backend/app/price/boq_sheet.py#L178) | — | `_heading_rows()`, `_get()`, `_SL.search()`, `_find()`, `_RATE.search()`, `_BID_RATE.search()` |
| [`_header`](../backend/app/price/boq_sheet.py#L205) | — | `_SL.search()`, `_ITEM_NO.search()`, `_DESC.search()`, `_columns()` |
| [`_rows`](../backend/app/price/boq_sheet.py#L217) | — | `_get()`, `_decimal()`, `_NUMBER.fullmatch()`, `_TOTAL.match()`, `BoqRow()` |
| [`read_priced_boq`](../backend/app/price/boq_sheet.py#L246) | The BOQ's items, in order, with the bidder's rate for each. | `sheets_of()`, `_header()`, `_rows()`, `BoqError()` |

## price/comparative_xlsx.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`SheetBidder.heading`](../backend/app/price/comparative_xlsx.py#L49) | — | — |
| [`_sl`](../backend/app/price/comparative_xlsx.py#L66) | — | `Decimal()` |
| [`build`](../backend/app/price/comparative_xlsx.py#L73) | — | `Workbook()`, `get_column_letter()`, `data.created_at.astimezone()`, `ws.merge_cells()`, `put()`, `ws.cell()`, … |
| [`build.put`](../backend/app/price/comparative_xlsx.py#L88) | — | `ws.cell()` |
| [`build.banner`](../backend/app/price/comparative_xlsx.py#L106) | — | `ws.merge_cells()`, `put()`, `ws.cell()` |
| [`build.letter`](../backend/app/price/comparative_xlsx.py#L164) | — | `get_column_letter()` |

## price/sheet.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_dec`](../backend/app/price/sheet.py#L22) | — | `Decimal()` |
| [`_str`](../backend/app/price/sheet.py#L26) | — | — |
| [`amount`](../backend/app/price/sheet.py#L30) | — | — |
| [`Rank.label`](../backend/app/price/sheet.py#L51) | — | — |
| [`state`](../backend/app/price/sheet.py#L55) | The tender's price sheet (a copy: change it, then save it with `saved`). | `price.setdefault()` |
| [`saved`](../backend/app/price/sheet.py#L63) | New tender details with this price sheet (a new dict, so the JSONB change is seen). | — |
| [`items_of`](../backend/app/price/sheet.py#L68) | — | `Item()`, `_dec()` |
| [`rates_of`](../backend/app/price/sheet.py#L75) | — | `_dec()` |
| [`_same_sl`](../backend/app/price/sheet.py#L80) | — | `Decimal()` |
| [`take_boq`](../backend/app/price/sheet.py#L87) | The rates of a priced BOQ, checked against the tender's items (which the first BOQ sets). | `_str()`, `items_of()`, `BoqError()`, `Decimal()`, `_same_sl()`, `amount()` |
| [`rank`](../backend/app/price/sheet.py#L135) | Lowest total first; equal totals share a rank. | `Rank()` |
| [`ranked_of`](../backend/app/price/sheet.py#L151) | — | `Rank()`, `Decimal()` |
| [`ranked_entry`](../backend/app/price/sheet.py#L158) | — | `datetime.now()` |

## reports/fonts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`marathi_font`](../backend/app/reports/fonts.py#L32) | Registers the Marathi font, once. | `DEVANAGARI_FILE.is_file()`, `importlib.util.find_spec()`, `pdfmetrics.registerFont()`, `TTFont()`, `pdfmetrics.registerFontFamily()` |
| [`_english`](../backend/app/reports/fonts.py#L45) | — | `text.encode()`, `escape()` |
| [`_marathi`](../backend/app/reports/fonts.py#L53) | The font has English letters and signs too, so "(विद्युत)," is all in the one font. | `pdfmetrics.getFont()`, `ord()`, `escape()` |
| [`paragraph`](../backend/app/reports/fonts.py#L61) | A paragraph of plain text (its markup is escaped), each word in a font with its letters. | `_MARATHI.search()`, `Paragraph()`, `_english()`, `marathi_font()`, `_marathi()`, `text.split()`, … |

## reports/shortfall_letter.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`content`](../backend/app/reports/shortfall_letter.py#L39) | — | `Content()`, `letter.bidder.removeprefix()` |
| [`_footer`](../backend/app/reports/shortfall_letter.py#L85) | — | `canvas.saveState()`, `canvas.setFillColor()`, `canvas.setFont()`, `canvas.drawRightString()`, `canvas.restoreState()` |
| [`pdf`](../backend/app/reports/shortfall_letter.py#L93) | Raises NotPrintable if the letter needs the Word file. | `content()`, `Table()`, `p()`, `before.setStyle()`, `TableStyle()`, `table.setStyle()`, … |
| [`pdf.p`](../backend/app/reports/shortfall_letter.py#L98) | — | `paragraph()` |
| [`_run`](../backend/app/reports/shortfall_letter.py#L182) | — | `escape()` |
| [`_par`](../backend/app/reports/shortfall_letter.py#L192) | — | — |
| [`_row`](../backend/app/reports/shortfall_letter.py#L198) | — | `_par()`, `_run()` |
| [`docx`](../backend/app/reports/shortfall_letter.py#L209) | — | `content()`, `_par()`, `_run()`, `_row()`, `io.BytesIO()`, `zipfile.ZipFile()`, … |

## reports/technical.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`ReportData.final`](../backend/app/reports/technical.py#L72) | Every bidder has a final result; otherwise the report is only a draft. | — |
| [`_plain`](../backend/app/reports/technical.py#L77) | The system's reason without the sentences about what the AI saw. | `re.split()`, `_AI_SENTENCE.search()` |
| [`_short`](../backend/app/reports/technical.py#L84) | — | `text.split()` |
| [`_why_not_met`](../backend/app/reports/technical.py#L89) | — | `_plain()`, `_short()` |
| [`_reason`](../backend/app/reports/technical.py#L96) | (result, reason) for one bid, from its final status and its failed requirements. | `_why_not_met()` |
| [`report_bids`](../backend/app/reports/technical.py#L110) | Each bid's result and reason, in the order the bids were added. | `active_checklist()`, `session.scalars()`, `select()`, `selectinload()`, `final_decisions_needing_review()`, `_reason()`, … |

## reports/technical_pdf.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_p`](../backend/app/reports/technical_pdf.py#L52) | — | `paragraph()` |
| [`inr`](../backend/app/reports/technical_pdf.py#L56) | Indian grouping: 12,34,56,789.00. | `groups.insert()` |
| [`_date`](../backend/app/reports/technical_pdf.py#L71) | — | `value.strftime()` |
| [`_grid`](../backend/app/reports/technical_pdf.py#L75) | — | `Table()`, `table.setStyle()`, `TableStyle()` |
| [`_tender_table`](../backend/app/reports/technical_pdf.py#L100) | — | `inr()`, `_date()`, `_grid()`, `_p()`, `table.setStyle()`, `TableStyle()` |
| [`_result_table`](../backend/app/reports/technical_pdf.py#L118) | — | `_p()`, `_grid()`, `colors.HexColor()`, `table.setStyle()`, `TableStyle()` |
| [`_signoff_table`](../backend/app/reports/technical_pdf.py#L144) | — | `_p()`, `cell.wrap()`, `_grid()` |
| [`_line`](../backend/app/reports/technical_pdf.py#L164) | One line of text at a fixed place, cut with "..." if it is too long for its width. | `_p()`, `line.wrap()`, `line.drawOn()` |
| [`_page_marks`](../backend/app/reports/technical_pdf.py#L175) | A canvas that knows the page count, so every page can say "Page X of Y". | `data.generated_at.astimezone()` |
| [`_page_marks.Marked.__init__`](../backend/app/reports/technical_pdf.py#L182) | — | `super()` |
| [`_page_marks.Marked.showPage`](../backend/app/reports/technical_pdf.py#L186) | — | `self._startPage()` |
| [`_page_marks.Marked.save`](../backend/app/reports/technical_pdf.py#L190) | — | `self._draw()`, `super()` |
| [`_page_marks.Marked._draw`](../backend/app/reports/technical_pdf.py#L199) | — | `self.saveState()`, `self.setFillColor()`, `colors.Color()`, `self.setFont()`, `self.translate()`, `self.rotate()`, … |
| [`render`](../backend/app/reports/technical_pdf.py#L238) | The PDF's bytes and its number of pages. | `io.BytesIO()`, `SimpleDocTemplate()`, `Paragraph()`, `_p()`, `_tender_table()`, `_result_table()`, … |
| [`generated_now`](../backend/app/reports/technical_pdf.py#L282) | — | `datetime.now()` |

## schemas/price.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_clean`](../backend/app/schemas/price.py#L10) | — | `value.split()` |
| [`PriceReopen._tidy`](../backend/app/schemas/price.py#L67) | — | `_clean()` |
| [`ComparativeCreate._tidy`](../backend/app/schemas/price.py#L77) | — | `_clean()` |

## schemas/report.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_clean`](../backend/app/schemas/report.py#L8) | — | `value.split()` |
| [`SignatoryIn._tidy`](../backend/app/schemas/report.py#L19) | — | `_clean()` |
| [`ReportCreate._tidy_office`](../backend/app/schemas/report.py#L31) | — | `_clean()`, `ValueError()` |
| [`ReportCreate._tidy_place`](../backend/app/schemas/report.py#L39) | — | `_clean()` |

## schemas/shortfall.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_can_still_reply`](../backend/app/schemas/shortfall.py#L18) | — | `datetime.now()`, `ZoneInfo()`, `timedelta()`, `ValueError()` |

## schemas/tender.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`TenderCreate._emd_below_cost`](../backend/app/schemas/tender.py#L32) | — | `ValueError()` |
| [`CompanyIn._gstin_holds_the_pan`](../backend/app/schemas/tender.py#L69) | — | `ValueError()` |

## schemas/text.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`one_line`](../backend/app/schemas/text.py#L13) | Trim, and turn every run of spaces or line breaks into one space. | `_CONTROL.search()`, `ValueError()`, `value.split()` |
| [`_possible_year`](../backend/app/schemas/text.py#L27) | Refuses only typing slips such as the year 0026; old and future tenders are fine. | `datetime.now()`, `ValueError()` |

## schemas/user.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_normalise_email`](../backend/app/schemas/user.py#L20) | — | `ValueError()`, `_EMAIL.match()` |
| [`UserUpdate._no_empty_values`](../backend/app/schemas/user.py#L53) | — | `ValueError()` |

## schemas/verification.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`ReviewedFacts.fields_for`](../backend/app/schemas/verification.py#L59) | — | `self.model_dump()`, `fields.keys()`, `ValueError()` |

## seed.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`seed`](../backend/app/seed.py#L30) | Returns which rows were created (True) or already there (False). | `session.scalar()`, `select()`, `Department()`, `session.flush()`, `User()`, `hash_password()`, …. Commits a database transaction, flushes database writes. |
| [`main`](../backend/app/seed.py#L66) | — | `logging.basicConfig()`, `get_settings()`, `get_session_factory()`, `seed()`, `secret.get_secret_value()`, `log.info()`, … |

## services/access.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`can_access_department`](../backend/app/services/access.py#L19) | — | — |
| [`_not_found`](../backend/app/services/access.py#L23) | — | `HTTPException()` |
| [`get_tender_for`](../backend/app/services/access.py#L27) | — | `can_access_department()`, `_not_found()` |
| [`get_bid_for`](../backend/app/services/access.py#L34) | — | `get_tender_for()`, `_not_found()` |
| [`get_document_for`](../backend/app/services/access.py#L44) | — | `_not_found()`, `get_tender_for()` |

## services/amounts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_one_slip`](../backend/app/services/amounts.py#L18) | One digit added, left out or changed, or two neighbours swapped. | — |
| [`corrected`](../backend/app/services/amounts.py#L36) | The amount as it is written in the quote, if `value` is a slip of it; else None. | `_AMOUNT.finditer()`, `_one_slip()`, `given.endswith()`, `near.pop()` |
| [`correct_amounts`](../backend/app/services/amounts.py#L52) | A reading with its slipped amounts corrected; the same object if there are none. | `name.endswith()`, `corrected()` |

## services/audit.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`record_audit`](../backend/app/services/audit.py#L17) | — | `AuditLog()` |

## services/bid_check.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`former_names`](../backend/app/services/bid_check.py#L64) | (old name, new name) on every certificate of change of name among the pages read. | `FORMER_NAME.finditer()` |
| [`limits`](../backend/app/services/bid_check.py#L75) | The criterion's limits for this tender in words, e.g. "min average turnover: Rs. 67,27,250". | `check.thresholds()`, `key.removesuffix()`, `shown()`, `rupees()`, `with_rupees()` |
| [`limits.shown`](../backend/app/services/bid_check.py#L87) | — | `key.endswith()`, `rupees()`, `value.strftime()` |
| [`requirement_for`](../backend/app/services/bid_check.py#L105) | One checklist criterion as the AI is asked about it in the bid check. | `limits()`, `CHECKED_BY_CODE.format()`, `with_rupees()`, `Requirement()` |
| [`requirements_for`](../backend/app/services/bid_check.py#L123) | The checklist as the AI is asked about it for one bidder. | `verify()`, `requirement_for()` |
| [`uploads`](../backend/app/services/bid_check.py#L140) | The files as uploaded; the parts of a merged file are inside them. | `select()`, `Document.part_of.is_()`, `session.scalars()` |
| [`fingerprint`](../backend/app/services/bid_check.py#L150) | — | — |
| [`is_for`](../backend/app/services/bid_check.py#L154) | — | `fingerprint()` |
| [`all_pages_seen`](../backend/app/services/bid_check.py#L163) | Did the AI see every page? | — |
| [`answers_for`](../backend/app/services/bid_check.py#L172) | criterion id -> the AI's answer; empty unless it is about these files and checklist. | `is_for()`, `uploads()` |
| [`is_running`](../backend/app/services/bid_check.py#L183) | — | `uuid.UUID()`, `datetime.now()` |
| [`start`](../backend/app/services/bid_check.py#L195) | Queue the comparison if these files were not compared with this checklist yet. | `uploads()`, `is_for()`, `is_running()`, `new_job()`, `fingerprint()` |

## services/checklist_ahead.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Ahead.as_json`](../backend/app/services/checklist_ahead.py#L37) | — | `asdict()` |
| [`_current_job`](../backend/app/services/checklist_ahead.py#L41) | The latest reading, if it was of the tender papers as they are now. | `session.scalar()`, `select()`, `Job.created_at.desc()`, `requirements.fingerprint()`, `source_documents()` |
| [`start`](../backend/app/services/checklist_ahead.py#L55) | The job that reads the values, or None if it is not needed: there is a checklist, no notice yet, or the papers were read (or are being read) already. | `draft_criteria()`, `source_documents()`, `_current_job()`, `requirements.latest_job()`, `requirements.is_running()`, `requirements.current_reading()`, … |
| [`result`](../backend/app/services/checklist_ahead.py#L74) | What was read ahead, waiting for it if the worker is reading right now. | `_current_job()`, `asyncio.sleep()`, `uuid.UUID()`, `Ahead()`, `Notice()` |

## services/checklist_starter.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`not_asked`](../backend/app/services/checklist_starter.py#L76) | The standard checks that the tender papers, all of them read, do not ask for. | — |
| [`_key`](../backend/app/services/checklist_starter.py#L104) | — | — |
| [`_schema`](../backend/app/services/checklist_starter.py#L108) | — | `_key()`, `fact()` |
| [`_schema.fact`](../backend/app/services/checklist_starter.py#L109) | — | — |
| [`read_notice`](../backend/app/services/checklist_starter.py#L133) | Ask the AI for the checklist values in the latest tender notice. | `_key()`, `asyncio.to_thread()`, `get_settings()`, `llm.complete_json()`, `Text()`, `_content()`, … |
| [`is_complete`](../backend/app/services/checklist_starter.py#L179) | — | `_key()` |
| [`combined`](../backend/app/services/checklist_starter.py#L183) | `first`'s values, and `second`'s where `first` has none; each keeps its own file. | `Notice()` |
| [`without_amounts`](../backend/app/services/checklist_starter.py#L195) | The notice without the amounts of these checks: the tender gives two, so the officer fills in the right one. | `_key()`, `Notice()` |
| [`notice_from_reading`](../backend/app/services/checklist_starter.py#L204) | The checklist values from a finished reading of all the tender papers (app/jobs/read_requirements.py), so the notice is not read and paid for again. | `_key()`, `iter()`, `Notice()` |
| [`starter_criteria`](../backend/app/services/checklist_starter.py#L229) | — | `get_settings()`, `load_template()`, `template.params_for()`, `not_asked()`, `dict.fromkeys()`, `ELECTRICAL.search()`, … |

## services/checklists.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`lock_tender`](../backend/app/services/checklists.py#L33) | — | `session.execute()`, `select()` |
| [`active_checklist`](../backend/app/services/checklists.py#L42) | — | `session.scalar()`, `select()`, `TenderChecklist.superseded_at.is_()` |
| [`boq_documents`](../backend/app/services/checklists.py#L51) | The tender's own blank BOQ. | `select()`, `Document.bid_id.is_()`, `Document.precheck_id.is_()`, `session.scalars()`, `query.order_by()` |
| [`source_documents`](../backend/app/services/checklists.py#L63) | — | `session.scalars()`, `select()`, `Document.bid_id.is_()`, `Document.precheck_id.is_()`, `Document.doc_type.in_()` |
| [`source_manifest`](../backend/app/services/checklists.py#L79) | — | — |
| [`require_current_checklist`](../backend/app/services/checklists.py#L91) | — | `HTTPException()`, `source_manifest()`, `source_documents()` |
| [`snapshot`](../backend/app/services/checklists.py#L105) | — | — |
| [`draft_criteria`](../backend/app/services/checklists.py#L118) | — | `select()`, `Criterion.checklist_id.is_()`, `session.scalars()` |
| [`_incomplete`](../backend/app/services/checklists.py#L127) | A check that has a value the officer must still give. | — |
| [`confirm_version`](../backend/app/services/checklists.py#L144) | Freeze the draft as a new version, or return the active one if nothing changed. | `draft_criteria()`, `HTTPException()`, `source_documents()`, `validate_params()`, `_incomplete()`, `source_manifest()`, …. Flushes database writes, records an audit entry. |
| [`_find_pages`](../backend/app/services/checklists.py#L235) | — | `page_texts()`, `re.search()` |
| [`suggest_clauses`](../backend/app/services/checklists.py#L249) | Suggest pages to review. | `asyncio.to_thread()`, `suggestions.setdefault()` |

## services/criteria.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`tender_facts`](../backend/app/services/criteria.py#L13) | — | `end.astimezone()`, `TenderFacts()` |

## services/document_parts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`parts_of`](../backend/app/services/document_parts.py#L22) | — | `select()`, `session.scalars()` |
| [`part_key`](../backend/app/services/document_parts.py#L31) | — | — |
| [`new_part`](../backend/app/services/document_parts.py#L35) | — | `parent.original_filename.removesuffix()`, `Document()`, `uuid.uuid4()` |
| [`seen_by_officer`](../backend/app/services/document_parts.py#L56) | — | — |
| [`read_with_ai`](../backend/app/services/document_parts.py#L60) | The job that reads one file as the type the officer gave it. | `new_job()` |

## services/document_upload.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`clean_filename`](../backend/app/services/document_upload.py#L29) | Keep the uploader's file name for display only (storage uses our own key). | `_UNSAFE.sub()` |
| [`is_pending`](../backend/app/services/document_upload.py#L36) | Still being checked or read in the background. | — |
| [`_refuse_second_copy`](../backend/app/services/document_upload.py#L44) | The same file, uploaded twice for the same purpose (a double click, or a file picked again), would be read and paid for twice. | `session.execute()`, `select()`, `session.scalars()`, `Document.bid_id.is_not_distinct_from()`, `Document.precheck_id.is_not_distinct_from()`, `Document.doc_type.is_not_distinct_from()`, … |
| [`store_upload`](../backend/app/services/document_upload.py#L69) | Stores the file, records the document and inspection job, then publishes the job ID after committing. | `get_settings()`, `clean_filename()`, `asyncio.to_thread()`, `HTTPException()`, `uuid.uuid4()`, `Document()`, …. Commits a database transaction, publishes a job, records an audit entry. |

## services/draft_tender.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`completion_months`](../backend/app/services/draft_tender.py#L51) | "6 Months" -> 6, "180 Days" -> 6, "1 Year" -> 12; templates name it differently. | `_PERIOD.match()` |
| [`_amount`](../backend/app/services/draft_tender.py#L67) | — | `parse_amount()`, `Decimal()` |
| [`_moment`](../backend/app/services/draft_tender.py#L77) | — | `parse_datetime()` |
| [`tender_values`](../backend/app/services/draft_tender.py#L87) | The tender's own columns from the draft's values. | `_amount()`, `NotReady()`, `_moment()`, `completion_months()` |
| [`_details`](../backend/app/services/draft_tender.py#L113) | — | — |
| [`tender_of`](../backend/app/services/draft_tender.py#L129) | — | `session.scalar()`, `select()` |
| [`tender_problem`](../backend/app/services/draft_tender.py#L133) | Why the draft has no tender in the Tenders section yet, in words for the officer. | `tender_of()`, `tender_values()`, `session.scalar()`, `select()` |
| [`_filename`](../backend/app/services/draft_tender.py#L152) | — | — |
| [`link_tender`](../backend/app/services/draft_tender.py#L158) | Create or update the draft's tender and point its documents to this version's files. | `tender_values()`, `tender_of()`, `session.scalar()`, `select()`, `Tender()`, `uuid.uuid4()`, …. Flushes database writes, records an audit entry. |

## services/evaluation.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`final_decisions_needing_review`](../backend/app/services/evaluation.py#L43) | Final statuses whose underlying single-bid verification is no longer current. | `active_checklist()`, `source_manifest()`, `source_documents()`, `session.scalars()`, `select()`, `Criterion.mandatory.is_()`, … |
| [`_checked_facts`](../backend/app/services/evaluation.py#L98) | What the AI read, with the officer's own answers on top (those always win). | `DocFacts()` |
| [`bid_facts`](../backend/app/services/evaluation.py#L121) | — | `session.scalars()`, `select()`, `Document.doc_type.is_distinct_from()`, `_checked_facts()`, `DocFacts()`, `BidFacts()`, … |
| [`criteria_of`](../backend/app/services/evaluation.py#L156) | — | `select()`, `session.scalars()` |
| [`results_of`](../backend/app/services/evaluation.py#L169) | — | `select()`, `selectinload()`, `session.scalars()` |
| [`_moved`](../backend/app/services/evaluation.py#L184) | Is the proof the officer saw gone? | `places()` |
| [`_moved.places`](../backend/app/services/evaluation.py#L187) | — | — |
| [`checklist_tender_facts`](../backend/app/services/evaluation.py#L193) | The tender values a confirmed checklist was made with (they don't follow later edits). | `TenderFacts()`, `Decimal()`, `date.fromisoformat()`, `datetime.fromisoformat()` |
| [`evaluate_bid`](../backend/app/services/evaluation.py#L205) | `waiting`: the AI's comparison has just been started and will run this again. | `bid_facts()`, `tender_facts()`, `checklist_tender_facts()`, `get_settings()`, `answers_for()`, `all_pages_seen()`, …. Flushes database writes. |
| [`summarise`](../backend/app/services/evaluation.py#L282) | — | `BidSummary()` |

## services/highlights.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_letters`](../backend/app/services/highlights.py#L69) | Only its letters and digits; "४८०६३" is the number 48063. | `text.casefold()`, `ch.isalnum()`, `unicodedata.decimal()` |
| [`_around`](../backend/app/services/highlights.py#L75) | — | — |
| [`text_words`](../backend/app/services/highlights.py#L83) | The words of a PDF page's text layer; [] for a scan without one. | `pdfium.PdfDocument()`, `page.get_textpage()`, `text.count_chars()`, `pdfium.raw.FPDFText_GetUnicode()`, `chr()`, `ch.isspace()`, … |
| [`text_words.on_page`](../backend/app/services/highlights.py#L94) | As the page is shown: turned and cropped the way the viewer draws it. | `c_int()`, `pdfium.raw.FPDF_PageToDevice()` |
| [`ocr_words`](../backend/app/services/highlights.py#L121) | The words Tesseract reads on a page picture; None if it is not installed or fails. | `subprocess.run()`, `get_settings()`, `log.warning()`, `read_tsv()`, `done.stdout.decode()` |
| [`read_tsv`](../backend/app/services/highlights.py#L138) | Tesseract's table: its first row is the page, and each word has its line and place. | `csv.DictReader()`, `io.StringIO()`, `lines.setdefault()`, `Word()` |
| [`find_words`](../backend/app/services/highlights.py#L159) | The place of `wanted` among a page's words, one box per line; [] if it is not there. | `_letters()`, `_exact()`, `_close()`, `Counter()`, `groupby()`, `_around()` |
| [`find_value`](../backend/app/services/highlights.py#L184) | The place of a value itself, first among the words already found for it (`inside`). | `_covers()`, `ways_to_write()`, `re.search()`, `_number()`, `find_words()` |
| [`_covers`](../backend/app/services/highlights.py#L198) | — | — |
| [`ways_to_write`](../backend/app/services/highlights.py#L203) | 2029-11-28 is "28/11/2029" or "28 Nov 2029" on paper, and 81600 is "81,600.00". | `re.match()`, `date.fromisoformat()`, `_ending()`, `re.fullmatch()`, `value.split()` |
| [`parts_of`](../backend/app/services/highlights.py#L224) | What to look for on the page: every amount of a table by year, or the value itself. | `parts_of()`, `dict.fromkeys()` |
| [`_ending`](../backend/app/services/highlights.py#L235) | — | — |
| [`_number`](../backend/app/services/highlights.py#L239) | The first place with exactly these letters and digits, not as a part of a longer number. | `_letters()`, `text.translate()`, `target.translate()`, `page.find()`, `ends()`, `target.isdigit()`, … |
| [`_number.ends`](../backend/app/services/highlights.py#L248) | May the value begin or end between these two letters? "Rs.500" holds 500. | — |
| [`_apart`](../backend/app/services/highlights.py#L264) | Are these the numbers of two columns, "15" and "2,860", and not one number 1,52,860? | `pairwise()` |
| [`_exact`](../backend/app/services/highlights.py#L273) | The places of the letters of `target` in the page's letters. | `text.find()` |
| [`_close`](../backend/app/services/highlights.py#L287) | The matching letters of the run of words most like `target`, if it is like enough. | `SequenceMatcher()`, `matcher.set_seq1()`, `matcher.real_quick_ratio()`, `matcher.quick_ratio()`, `matcher.ratio()`, `matcher.get_matching_blocks()` |
| [`find_title`](../backend/app/services/highlights.py#L304) | The heading of a document whose title is a description: "Manufacturer's Authorization Form from Signify India" stands under "MANUFACTURER'S AUTHORIZATION FORM". | `re.split()`, `_letters()`, `groupby()`, `product()`, `_telling()`, `_same_run()`, … |
| [`find_facts`](../backend/app/services/highlights.py#L327) | For a sentence that is the AI's own and is not printed on the page: "Tender fee Rs. 2,860; EMD Rs. 1,50,000; total Rs. 1,52,860". | `_numbers()`, `_number()`, `ways_to_write()`, `_phrases()`, `dict.fromkeys()` |
| [`_numbers`](../backend/app/services/highlights.py#L342) | The amounts, numbers and dates in a sentence. | `re.sub()`, `re.findall()`, `token.rstrip()`, `re.fullmatch()`, `dict.fromkeys()` |
| [`_numbers.day`](../backend/app/services/highlights.py#L346) | — | `match.groups()`, `month.isdigit()`, `names.index()` |
| [`_phrases`](../backend/app/services/highlights.py#L366) | The runs of words that a sentence and the page have in common, with how many telling words and letters each has. | `_letters()`, `text.split()`, `_same_word()`, `_same_run()`, `map()`, `groupby()`, … |
| [`_telling`](../backend/app/services/highlights.py#L395) | — | `name.isdigit()` |
| [`_same_run`](../backend/app/services/highlights.py#L399) | How far a line and a title say the same: the telling words, and the last word's place. | `_same_word()`, `_telling()` |
| [`_same_word`](../backend/app/services/highlights.py#L420) | — | `b.isdigit()`, `SequenceMatcher()` |
| [`ways_to_say`](../backend/app/services/highlights.py#L431) | A title, the title without what is added in brackets, and the same in the other language, "Licence (अनुज्ञप्ती)". | `re.sub()`, `DEVANAGARI.search()`, `re.findall()`, `dict.fromkeys()` |
| [`reader_key`](../backend/app/services/highlights.py#L457) | — | — |
| [`languages_of`](../backend/app/services/highlights.py#L461) | — | `DEVANAGARI.search()` |
| [`_scanned_words`](../backend/app/services/highlights.py#L465) | The words of a scanned page: the saved ones, or read now and added to them. | `reader_key()`, `page_picture()`, `ocr_words()`, `read_lines()`, `Word()` |
| [`read_scans`](../backend/app/services/highlights.py#L486) | Read these pages with Tesseract, if they are scans and not saved yet. | `asyncio.get_running_loop()`, `asyncio.gather()`, `one()` |
| [`read_scans.one`](../backend/app/services/highlights.py#L492) | — | `asyncio.to_thread()`, `loop.run_in_executor()` |
| [`_first_found`](../backend/app/services/highlights.py#L504) | — | `find_words()` |
| [`_find_all`](../backend/app/services/highlights.py#L508) | — | `_first_found()`, `find_title()`, `find_facts()`, `find_value()` |
| [`_still_wanted`](../backend/app/services/highlights.py#L526) | What another reader should look for. | — |
| [`locate`](../backend/app/services/highlights.py#L532) | name -> where its words are on its page ([] if they could not be found). | `pages.setdefault()`, `asyncio.gather()`, `on_page()` |
| [`locate.on_page`](../backend/app/services/highlights.py#L547) | — | `asyncio.to_thread()`, `_find_all()`, `_still_wanted()`, `languages_of()`, `reader_key()`, `asyncio.get_running_loop()` |

## services/jobs.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`JobQueue.enqueue`](../backend/app/services/jobs.py#L25) | — | — |
| [`CeleryJobQueue.enqueue`](../backend/app/services/jobs.py#L29) | — | `run_job_task.delay()` |
| [`get_job_queue`](../backend/app/services/jobs.py#L36) | FastAPI dependency. | `CeleryJobQueue()` |
| [`unfinished_jobs`](../backend/app/services/jobs.py#L44) | The recent jobs that wait or that say they are running, oldest first. | `session.scalars()`, `select()`, `Job.status.in_()`, `datetime.now()` |
| [`new_job`](../backend/app/services/jobs.py#L57) | — | `Job()`, `uuid.uuid4()` |

## services/page_reader.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_reader`](../backend/app/services/page_reader.py#L32) | None if it is not installed: the page is then only read by Tesseract. | `log.warning()`, `get_settings()`, `model.is_file()`, `_reader()`, `RapidOCR()` |
| [`forget_models`](../backend/app/services/page_reader.py#L56) | Give back the memory of the models (some 500 MB in every worker process). | `_reader.cache_clear()`, `gc.collect()` |
| [`read_lines`](../backend/app/services/page_reader.py#L62) | The lines of a page picture, each word with its place; None if it could not be read. | `_reader()`, `Image.open()`, `io.BytesIO()`, `_read()`, `image.rotate()`, `turn_back()`, … |
| [`_read`](../backend/app/services/page_reader.py#L83) | The lines, how much was read surely, and the share of the lines that stand upright. | `np.asarray()`, `reader()`, `_share()`, `text.split()`, `split_line()` |
| [`_share`](../backend/app/services/page_reader.py#L103) | — | — |
| [`split_line`](../backend/app/services/page_reader.py#L109) | The words of a line that came without their own places: shared out by their letters. | `text.split()`, `text.index()` |
| [`turn_back`](../backend/app/services/page_reader.py#L123) | A place on the picture turned `turn` degrees to the left, on the picture as it was. | — |

## services/page_words.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`saved_words`](../backend/app/services/page_words.py#L25) | What was read before of this file (of these pages), whoever uploaded it. | `select()`, `query.where()`, `PageWords.page.in_()`, `Word()`, `session.execute()` |
| [`save_words`](../backend/app/services/page_words.py#L42) | False if the file was deleted in the meantime. | `session.begin_nested()`, `session.execute()`, `insert()` |
| [`places`](../backend/app/services/page_words.py#L66) | locate() with the saved words; what had to be read now is saved. | `saved_words()`, `highlights.locate()`, `save_words()` |
| [`wanted_of`](../backend/app/services/page_words.py#L82) | What the viewer marks in a document: its title and every value the AI read. `file`: the upload it is in. | `load_document_types()`, `ways_to_say()`, `Wanted()`, `parts_of()` |

## services/paper_values.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_Page.__init__`](../backend/app/services/paper_values.py#L85) | — | — |
| [`_Page.place`](../backend/app/services/paper_values.py#L88) | — | `words.split()` |
| [`_amount`](../backend/app/services/paper_values.py#L97) | — | `Decimal()`, `re.sub()` |
| [`_said`](../backend/app/services/paper_values.py#L101) | Every match on the page, in the order it is printed. | `re.finditer()`, `iter()` |
| [`_choices`](../backend/app/services/paper_values.py#L107) | Each different amount once, with every page it is on. | `choices.setdefault()`, `page.place()` |
| [`_fees`](../backend/app/services/paper_values.py#L119) | — | `_said()`, `_amount()` |
| [`_earnest_money`](../backend/app/services/paper_values.py#L127) | — | `format()`, `cost.to_integral_value()`, `_said()`, `_amount()`, `plausible_emd()` |
| [`_first`](../backend/app/services/paper_values.py#L139) | — | `_said()` |
| [`_works`](../backend/app/services/paper_values.py#L143) | The three ways to qualify, if one sentence gives at least two of them and no other page gives other percentages. | `re.finditer()`, `given.setdefault()`, `page.place()` |
| [`_yearly`](../backend/app/services/paper_values.py#L166) | Where the papers calculate the work's yearly value: "26206204 /300 = 87354 x 365". | `re.finditer()`, `_amount()`, `page.place()` |
| [`find_values`](../backend/app/services/paper_values.py#L175) | What the papers say, ready to be saved (JSON). | `_choices()`, `_fees()`, `_earnest_money()`, `_works()`, `_yearly()`, `_first()`, … |
| [`_read`](../backend/app/services/paper_values.py#L197) | — | `page_texts()`, `_Page()`, `text.split()`, `find_values()` |
| [`remember_papers`](../backend/app/services/paper_values.py#L208) | Save what the papers say for the checklist screen, and nothing else: also for a draft made before the papers changed, or a checklist that is confirmed. | `read_papers()`, `lock_tender()`, `session.commit()`. Commits a database transaction. |
| [`read_papers`](../backend/app/services/paper_values.py#L219) | The values found in the papers as they are now; read again only when they change. | `source_documents()`, `tender.estimated_cost.normalize()`, `documents.sort()`, `asyncio.to_thread()` |
| [`_standard`](../backend/app/services/paper_values.py#L243) | The values that are only the department's standard: they may be replaced. | — |
| [`_put`](../backend/app/services/paper_values.py#L251) | Fill values in, with the place they were found (None keeps the place it has). | `validate_params()`, `_standard()`, `dict.fromkeys()` |
| [`_note`](../backend/app/services/paper_values.py#L272) | Something for the officer to see beside the values, with its place in the papers. | `_standard()` |
| [`_ask`](../backend/app/services/paper_values.py#L286) | Keep the value, but the officer is asked to check it. | `dict.fromkeys()` |
| [`_payment`](../backend/app/services/paper_values.py#L295) | `guessed`: an amount the program itself had put on the tender when it was uploaded. | `_put()` |
| [`fill_draft`](../backend/app/services/paper_values.py#L307) | `contested`: the payments for which the AI saw two amounts in the papers. | `_payment()`, `_put()`, `_note()`, `_ask()`, `_standard()` |
| [`_same_moment`](../backend/app/services/paper_values.py#L342) | — | `datetime.fromisoformat()` |
| [`_correct_tender`](../backend/app/services/paper_values.py#L352) | Correct what the program itself had read wrongly at upload. | `datetime.fromisoformat()`, `_same_moment()`, `when.isoformat()`, `Decimal()` |
| [`fill_from_papers`](../backend/app/services/paper_values.py#L386) | Fill the draft checklist's empty and standard values from the tender papers. | `active_checklist()`, `read_papers()`, `snapshot()`, `requirements.latest_job()`, `requirements.contested()`, `fill_draft()`, …. Records an audit entry. |
| [`shown`](../backend/app/services/paper_values.py#L423) | What the checklist screen shows beside the values: what the papers print and where, and the yearly value with the completion period it is calculated from (days, or the months entered… | `tender_facts()` |

## services/precheck.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`tender_criteria`](../backend/app/services/precheck.py#L45) | The tender's criteria, or, if the officer hasn't set any yet, the template's (built in memory, never saved) so bidders can still check against the standard rules. | `session.scalars()`, `select()`, `load_template()`, `Criterion()`, `template.params_for()` |
| [`_doc_facts`](../backend/app/services/precheck.py#L74) | — | `DocFacts()` |
| [`_file_flags`](../backend/app/services/precheck.py#L86) | — | — |
| [`run_precheck`](../backend/app/services/precheck.py#L109) | — | `session.scalars()`, `select()`, `tender_criteria()`, `BidFacts()`, `_doc_facts()`, `judge_similar_works()`, … |

## services/progress.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_job`](../backend/app/services/progress.py#L37) | — | `uuid.UUID()` |
| [`percent_done`](../backend/app/services/progress.py#L43) | 0 until the first page is read, then page by page, then document by document. 100 only when nothing is left to do. | — |
| [`_file`](../backend/app/services/progress.py#L62) | — | `_job()`, `DocumentProgress()`, `FileProgress()`, `FoundKind()`, `percent_done()` |
| [`bid_progress`](../backend/app/services/progress.py#L96) | — | `session.scalars()`, `select()`, `_file()`, `bid_check.is_running()`, `_job()`, `RequirementProgress()`, … |

## services/regions.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`load_regions`](../backend/app/services/regions.py#L26) | — | `yaml.safe_load()`, `get_settings()`, `re.escape()`, `re.compile()`, `Region()` |
| [`region_codes`](../backend/app/services/regions.py#L43) | — | `load_regions()` |
| [`guess_region`](../backend/app/services/regions.py#L47) | The region whose districts the text names most often; None if it names none. | `load_regions()`, `region.pattern.finditer()` |

## services/requirements.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`latest_job`](../backend/app/services/requirements.py#L51) | — | `session.scalar()`, `select()`, `Job.created_at.desc()` |
| [`is_running`](../backend/app/services/requirements.py#L60) | — | `datetime.now()` |
| [`current_reading`](../backend/app/services/requirements.py#L68) | The latest reading of all the tender papers, if it finished and the papers have not changed since; else None. | `latest_job()`, `is_current()` |
| [`fingerprint`](../backend/app/services/requirements.py#L77) | — | — |
| [`is_current`](../backend/app/services/requirements.py#L81) | — | `source_documents()`, `fingerprint()` |
| [`added_ids`](../backend/app/services/requirements.py#L86) | — | — |
| [`_letters`](../backend/app/services/requirements.py#L90) | — | `ch.isalnum()` |
| [`is_added`](../backend/app/services/requirements.py#L94) | Is it on the checklist already, from this reading or an earlier one? | `suggestion_id()`, `added_ids()`, `_letters()`, `SequenceMatcher()`, `c.title.removesuffix()`, `found_by.startswith()` |
| [`_amounts`](../backend/app/services/requirements.py#L121) | — | `re.findall()` |
| [`contested`](../backend/app/services/requirements.py#L126) | The payments for which the tender papers give two different amounts. | `_amounts()`, `re.search()` |
| [`is_unclear`](../backend/app/services/requirements.py#L140) | Only the officer can say which value is right: the papers give two amounts, or another value than the one already entered for this tender (a standard value may be replaced). | `contested()` |
| [`suggestion_id`](../backend/app/services/requirements.py#L153) | — | — |
| [`_evidence`](../backend/app/services/requirements.py#L157) | — | `suggestion_id()` |
| [`_merged`](../backend/app/services/requirements.py#L171) | — | — |
| [`_free_code`](../backend/app/services/requirements.py#L180) | — | — |
| [`add_suggestion`](../backend/app/services/requirements.py#L190) | The criterion for one suggestion and whether it is new. | `_merged()`, `validate_params()`, `_evidence()`, `load_template()`, `Criterion()`, `uuid.uuid4()`, … |
| [`add_to_draft`](../backend/app/services/requirements.py#L257) | Put one suggestion on the draft checklist. `officer` is None if the system ticked it. | `snapshot()`, `add_suggestion()`, `record_audit()`. Records an audit entry. |
| [`add_clear`](../backend/app/services/requirements.py#L286) | Tick every clear suggestion. | `NOT_IN_FILES.search()`, `ALL_PAPERS.search()`, `is_added()`, `is_unclear()`, `add_to_draft()` |
| [`tick_clear`](../backend/app/services/requirements.py#L310) | Tick the clear suggestions of a finished reading, once. | `latest_job()`, `lock_tender()`, `session.refresh()`, `draft_criteria()`, `active_checklist()`, `is_current()`, … |
| [`_drop_not_asked`](../backend/app/services/requirements.py#L331) | A draft made before the papers were read has the department's standard checks. | `not_asked()`, `record_audit()`, `snapshot()`, `draft.remove()`, `session.delete()`. Records an audit entry. |

## services/reuse.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`code_fingerprint`](../backend/app/services/reuse.py#L58) | — | `hashlib.sha256()`, `name.encode()`, `get_settings()`, `digest.hexdigest()` |
| [`reading_key`](../backend/app/services/reuse.py#L67) | The key of one kind of reading ("extract", "notes") of a file with these inputs. | `get_settings()`, `code_fingerprint()`, `hashlib.sha256()`, `json.dumps()` |
| [`extraction_key`](../backend/app/services/reuse.py#L81) | — | `get_settings()`, `reading_key()` |
| [`notes_key`](../backend/app/services/reuse.py#L96) | — | `reading_key()`, `get_settings()` |
| [`reused_extraction`](../backend/app/services/reuse.py#L102) | A copy of another document's facts read with this key, or None. | `session.execute()`, `select()`, `_saved()` |
| [`reused_notes`](../backend/app/services/reuse.py#L125) | A copy of another document's page notes read with this key, or None. | `session.execute()`, `select()`, `_saved()` |
| [`_saved`](../backend/app/services/reuse.py#L148) | — | `select()`, `session.scalars()` |
| [`keep`](../backend/app/services/reuse.py#L154) | Save a reading under its key; the caller commits. | `insert()`, `session.execute()`, `row.on_conflict_do_update()`, `func.now()` |
| [`keep_readings`](../backend/app/services/reuse.py#L165) | Before these files are deleted: keep what the AI read in them. | `session.refresh()`, `keep()` |
| [`check_key`](../backend/app/services/reuse.py#L178) | The key of one comparison: every word the AI is given, the files whose pages it may be shown, the models and the code. | `get_settings()`, `hashlib.sha256()`, `name.encode()`, `code.hexdigest()`, `json.dumps()` |
| [`keep_check`](../backend/app/services/reuse.py#L202) | Keep a comparison without its ids: the same file and checklist get new ones. | `keep()` |
| [`reused_check`](../backend/app/services/reuse.py#L220) | The answers of an earlier comparison with this key, or None. | `_saved()`, `Matching()` |

## services/shortfall_email.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_reply_by`](../backend/app/services/shortfall_email.py#L40) | — | `letter.reply_by.strftime()` |
| [`subject`](../backend/app/services/shortfall_email.py#L44) | — | — |
| [`plain_text`](../backend/app/services/shortfall_email.py#L48) | — | `_reply_by()` |
| [`html_text`](../backend/app/services/shortfall_email.py#L74) | — | `e()`, `_reply_by()` |
| [`build_message`](../backend/app/services/shortfall_email.py#L102) | — | `EmailMessage()`, `subject()`, `formatdate()`, `make_msgid()`, `message.set_content()`, `plain_text()`, … |
| [`send`](../backend/app/services/shortfall_email.py#L114) | Hand the email to the mail server. | `MailNotConfigured()`, `smtp_class()`, `server.starttls()`, `server.login()`, `settings.smtp_password.get_secret_value()`, `server.send_message()` |

## services/shortfalls.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_payment_reason`](../backend/app/services/shortfalls.py#L42) | Which part of a payment is not in order. | — |
| [`reason_for_bidder`](../backend/app/services/shortfalls.py#L65) | Why this is asked for, in words that can go to the bidder: the officer's own note, or the system's reason without what is meant for the officer. | `_payment_reason()`, `_ONE_LABEL.sub()`, `_LABELS.sub()`, `_REMARK.sub()`, `re.split()`, `_INTERNAL.search()` |
| [`suggested_items`](../backend/app/services/shortfalls.py#L85) | The requirements that are not met or not clear now, the failed ones first. | `active_checklist()`, `results_of()`, `results.sort()`, `SuggestedItem()`, `reason_for_bidder()` |
| [`missing_names`](../backend/app/services/shortfalls.py#L104) | — | — |
| [`letter_for`](../backend/app/services/shortfalls.py#L108) | — | `uuid.UUID()`, `session.execute()`, `select()`, `Criterion.id.in_()`, `ShortfallLetter()`, `item_of()` |
| [`letter_for.item_of`](../backend/app/services/shortfalls.py#L126) | — | `LetterItem()` |
| [`shortfall_of`](../backend/app/services/shortfalls.py#L145) | — | `session.scalar()`, `select()` |
| [`remaining_documents`](../backend/app/services/shortfalls.py#L149) | Files uploaded to the bid after the shortfall was sent: the remaining documents. | `session.scalars()`, `select()`, `Document.part_of.is_()` |

## services/signature_review.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`side_of`](../backend/app/services/signature_review.py#L41) | A first guess from the word next to the signature and the text of the page; the officer can change it. | `OF_A_FIRM.search()`, `page.casefold()`, `BIDDER.search()`, `DEPARTMENT.search()` |
| [`signatures_of`](../backend/app/services/signature_review.py#L51) | In the order of the pages. `lock`: they are going to be changed. | `session.execute()`, `select()`, `session.scalars()` |
| [`pass_on`](../backend/app/services/signature_review.py#L66) | Bring every signature that no officer decided in line with the ones an officer did. | — |
| [`similar_open`](../backend/app/services/signature_review.py#L80) | For one in review: the others in review that look like it, the most alike first. | — |
| [`like_decided`](../backend/app/services/signature_review.py#L88) | For one in review: the approved or rejected signature it looks most like. | — |

## services/signatures.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`draw_page`](../backend/app/services/signatures.py#L62) | The page as it is shown to people, SIDE pixels long. | `Image.open()`, `io.BytesIO()`, `image.convert()`, `pdfium.PdfDocument()`, `page.render()`, `page.get_size()`, … |
| [`_strokes`](../backend/app/services/signatures.py#L90) | (coloured pen, black), each 1 where there is ink, compared with the paper around it. | `cv2.cvtColor()`, `cv2.resize()`, `cv2.medianBlur()`, `np.hypot()`, `pen.astype()`, `black.astype()` |
| [`_stamps`](../backend/app/services/signatures.py#L110) | The round stamps on the page: centre and radius. | `cv2.resize()`, `cv2.GaussianBlur()`, `cv2.HoughCircles()`, `np.nonzero()`, `np.asarray()`, `np.hypot()`, … |
| [`_outside`](../backend/app/services/signatures.py#L130) | — | `ink.copy()`, `np.nonzero()`, `np.hypot()` |
| [`_round_line`](../backend/app/services/signatures.py#L139) | The circle most of the ink lies on: x, y, radius, share of the ink that is on it, and how much of the round has ink. | `np.random.default_rng()`, `np.stack()`, `rng.integers()`, `np.abs()`, `np.hypot()`, `np.arctan2()`, … |
| [`_is_stamp`](../backend/app/services/signatures.py#L174) | A signature's own curves are small, or a short piece of a wide round. | — |
| [`_without_stamp`](../backend/app/services/signatures.py#L184) | The signature without the stamp it touches. | `found.ink.sum()`, `np.nonzero()`, `_round_line()`, `_is_stamp()`, `found.ink.copy()`, `np.hypot()`, … |
| [`_crop`](../backend/app/services/signatures.py#L208) | Make `ink`, drawn over the found box, the new strokes, with the box around them. | `np.nonzero()`, `xs.min()`, `ys.min()`, `ys.max()`, `xs.max()` |
| [`_pieces`](../backend/app/services/signatures.py#L222) | Connected strokes that could be handwriting: (x, y, ink). | `cv2.morphologyEx()`, `np.ones()`, `cv2.connectedComponentsWithStats()`, `_outside()`, `rest.sum()`, `ink.sum()`, … |
| [`_handwritten`](../backend/app/services/signatures.py#L246) | Not a picture, a box of a table, a line. | `cv2.distanceTransform()`, `ink.sum()`, `np.nonzero()`, `long_rows.any()` |
| [`_label_near`](../backend/app/services/signatures.py#L260) | — | — |
| [`_is_printed`](../backend/app/services/signatures.py#L270) | The strokes are words that the text reader could read. | `re.sub()`, `PRINTED.search()` |
| [`find_signatures`](../backend/app/services/signatures.py#L282) | The signatures on a page (draw_page). `words`: what is printed on it and where; `notes`: what the AI wrote about the page, if it read it. | `_strokes()`, `_stamps()`, `LABEL.match()`, `NO_SIGNATURE.search()`, `A_SIGNATURE.search()`, `_pieces()`, … |
| [`_joined`](../backend/app/services/signatures.py#L325) | Strokes that stand together are one signature. | `np.zeros()` |
| [`_with_dots`](../backend/app/services/signatures.py#L350) | Add the small strokes around it: dots, a line below. | `_outside()`, `ink.sum()`, `found.ink.sum()`, `_crop()` |
| [`strokes_of`](../backend/app/services/signatures.py#L368) | The strokes in one size, in the middle of a square, so that two can be compared. | `np.nonzero()`, `ys.min()`, `ys.max()`, `xs.min()`, `xs.max()`, `cv2.resize()`, … |
| [`_shape`](../backend/app/services/signatures.py#L382) | — | `np.nonzero()`, `xs.max()`, `xs.min()`, `ys.max()`, `ys.min()` |
| [`likeness`](../backend/app/services/signatures.py#L387) | How much of the strokes lie on each other after the best small move, turn and change of size: 1.0 is the same picture. 0.0 also stands for "less than `at_least`". | `a.any()`, `b.any()`, `_shape()`, `_lies_on()` |
| [`_distance`](../backend/app/services/signatures.py#L399) | — | `cv2.distanceTransform()` |
| [`_lies_on`](../backend/app/services/signatures.py#L403) | — | `_distance()`, `np.array()`, `np.argwhere()`, `np.linspace()`, `cost()`, `cv2.getRotationMatrix2D()`, … |
| [`_lies_on.away`](../backend/app/services/signatures.py#L410) | — | `np.cos()`, `np.sin()`, `np.array()`, `np.rint()`, `np.full()` |
| [`_lies_on.cost`](../backend/app/services/signatures.py#L420) | — | `np.minimum()`, `away()` |

## services/storage.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Storage.__init__`](../backend/app/services/storage.py#L27) | — | `get_settings()`, `boto3.client()`, `s.s3_secret_key.get_secret_value()`, `BotoConfig()` |
| [`Storage.ensure_bucket`](../backend/app/services/storage.py#L40) | — | `self._client.head_bucket()`, `self._client.create_bucket()` |
| [`Storage.put`](../backend/app/services/storage.py#L46) | — | `self._client.upload_fileobj()` |
| [`Storage.read`](../backend/app/services/storage.py#L51) | — | `self._read()`, `log.warning()`, `type()`, `time.sleep()` |
| [`Storage._read`](../backend/app/services/storage.py#L61) | — | `bytes()`, `self._client.get_object()` |
| [`Storage.iter_chunks`](../backend/app/services/storage.py#L64) | Yields the file 1 MB at a time, so a large scan never sits whole in memory. | `self._client.get_object()`, `body.iter_chunks()`, `body.close()` |
| [`Storage.delete`](../backend/app/services/storage.py#L72) | — | `self._client.delete_object()` |
| [`Storage.exists`](../backend/app/services/storage.py#L75) | — | `self._client.head_object()` |
| [`is_draft_file`](../backend/app/services/storage.py#L89) | — | `key.startswith()` |
| [`get_storage`](../backend/app/services/storage.py#L93) | FastAPI dependency. | `Storage()` |

## services/tender_drafts.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`new_fields`](../backend/app/services/tender_drafts.py#L32) | — | — |
| [`plain_values`](../backend/app/services/tender_drafts.py#L38) | — | — |
| [`_changed`](../backend/app/services/tender_drafts.py#L42) | — | — |
| [`apply_intake`](../backend/app/services/tender_drafts.py#L49) | Merge the AI's reading. | `tidy()`, `_changed()`, `record_audit()`. Records an audit entry. |
| [`set_fields`](../backend/app/services/tender_drafts.py#L87) | The officer's own values (None clears a field). | `tidy()`, `fields.pop()`, `_changed()`, `record_audit()`. Records an audit entry. |
| [`questions`](../backend/app/services/tender_drafts.py#L127) | What the officer still has to answer, in form order. | `plain_values()`, `check_values()` |
| [`_key`](../backend/app/services/tender_drafts.py#L153) | — | — |
| [`_store`](../backend/app/services/tender_drafts.py#L157) | — | `asyncio.to_thread()`, `io.BytesIO()` |
| [`make_version`](../backend/app/services/tender_drafts.py#L167) | Generate the three documents (watermarked previews) from the draft's current values, and put them in the draft's tender in the Tenders section (created the first time). | `plain_values()`, `asyncio.to_thread()`, `session.scalar()`, `select()`, `func.coalesce()`, `func.max()`, …. Flushes database writes, records an audit entry. |
| [`_old_previews`](../backend/app/services/tender_drafts.py#L215) | Preview files of the older versions. | `session.scalars()`, `select()`, `Document.storage_key.in_()` |
| [`approve_version`](../backend/app/services/tender_drafts.py#L236) | Make the final (unwatermarked) files from the version's own saved values and lock it. | `asyncio.to_thread()`, `ValueError()`, `_key()`, `_store()`, `datetime.now()`, `record_audit()`, …. Flushes database writes, records an audit entry. |

## services/tender_papers.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`ReadPapers.words`](../backend/app/services/tender_papers.py#L58) | All the text of the PDFs (for the region). | — |
| [`ReadPapers.first_pages`](../backend/app/services/tender_papers.py#L63) | The text the AI may be asked about, if a detail was not found. | — |
| [`_bad`](../backend/app/services/tender_papers.py#L68) | — | `HTTPException()` |
| [`check_papers`](../backend/app/services/tender_papers.py#L72) | Every file checked (PDF or Excel, size); the same file added twice is kept once. | `_bad()`, `get_settings()`, `check_upload()`, `papers.setdefault()`, `Paper()` |
| [`_read`](../backend/app/services/tender_papers.py#L93) | — | `stream.seek()`, `stream.read()`, `PaperPage()`, `excel_text()`, `page_texts()`, `paper_kinds()`, … |
| [`read_papers`](../backend/app/services/tender_papers.py#L121) | Fills in each paper's kinds and pages, and reads the tender's details from them. | `_read()`, `ReadPapers()`, `read_paper_facts()` |
| [`set_kinds`](../backend/app/services/tender_papers.py#L130) | The officer's own answer to what each file contains ("notice,dtp"), one per file. | `_bad()`, `id()` |
| [`document_types`](../backend/app/services/tender_papers.py#L146) | The one document type each file is stored under. | — |

## services/uploads.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`sniff`](../backend/app/services/uploads.py#L40) | — | `head.startswith()`, `bytes.fromhex()`, `UploadRejected()` |
| [`_is_workbook`](../backend/app/services/uploads.py#L59) | Any ZIP can be named .xlsx; a real one holds a workbook. | `fileobj.seek()`, `zipfile.ZipFile()`, `archive.namelist()` |
| [`check_upload`](../backend/app/services/uploads.py#L69) | Reads the file once: detects its type, counts its size, and fingerprints it (SHA-256). | `hashlib.sha256()`, `fileobj.seek()`, `fileobj.read()`, `sniff()`, `UploadRejected()`, `_is_workbook()`, … |

## tender_docs/generate.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Generated.ok`](../backend/app/tender_docs/generate.py#L59) | — | — |
| [`_flat`](../backend/app/tender_docs/generate.py#L63) | — | `re.sub()` |
| [`generate`](../backend/app/tender_docs/generate.py#L67) | Raises FillError / XlsFillError (with the field to fix) if a value can't be placed. | `printable()`, `Generated()`, `_from_pages()`, `_estimate_pages()`, `fill_pdf()`, `template.blank()`, … |
| [`_estimate_pages`](../backend/app/tender_docs/generate.py#L171) | Draw Schedule B (and specifications) from the items; sets the DTP's page count. | `parse_items()`, `FillError()`, `draw_estimate_pages()`, `_page_count()`, `template.blank()` |
| [`_page_count`](../backend/app/tender_docs/generate.py#L199) | — | `pdf_text()` |
| [`_from_pages`](../backend/app/tender_docs/generate.py#L203) | A document that is some pages of another one already made (e.g. the notice = DTP p.4). | `pick_pages()`, `pages.index()`, `_flat()`, `pdf_text()` |

## tender_docs/items.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`Item.amount`](../backend/app/tender_docs/items.py#L47) | — | `Decimal()` |
| [`_below_thousand`](../backend/app/tender_docs/items.py#L51) | — | — |
| [`_whole_words`](../backend/app/tender_docs/items.py#L63) | — | `_below_thousand()` |
| [`rate_words`](../backend/app/tender_docs/items.py#L76) | 100.80 -> "Rs one hundred And eighty paisa only"; 20190 -> "Rs twenty thousand one hundred ninety Only" (the way the division's estimate software prints a rate). | `_whole_words()`, `_below_thousand()` |
| [`total_words`](../backend/app/tender_docs/items.py#L85) | 7190211 -> "RUPEES SEVENTY-ONE LAKHS NINETY THOUSAND TWO HUNDRED ELEVEN ONLY". | `_whole_words()` |
| [`figure`](../backend/app/tender_docs/items.py#L90) | — | — |
| [`total`](../backend/app/tender_docs/items.py#L94) | — | `Decimal()` |
| [`rounded`](../backend/app/tender_docs/items.py#L98) | — | `amount.quantize()`, `Decimal()` |
| [`_number`](../backend/app/tender_docs/items.py#L102) | — | `Decimal()`, `value.is_finite()`, `value.quantize()` |
| [`parse_items`](../backend/app/tender_docs/items.py#L111) | The rows as typed, checked. | `_number()`, `Item()` |

## tender_docs/pdf_fill.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`FillError.__init__`](../backend/app/tender_docs/pdf_fill.py#L42) | — | `super()` |
| [`_wide`](../backend/app/tender_docs/pdf_fill.py#L54) | — | — |
| [`object_text`](../backend/app/tender_docs/pdf_fill.py#L59) | — | `raw.FPDFTextObj_GetText()`, `bytes()` |
| [`_key`](../backend/app/tender_docs/pdf_fill.py#L66) | — | `ctypes.cast()` |
| [`_Writer.__init__`](../backend/app/tender_docs/pdf_fill.py#L78) | — | `raw.FPDFText_LoadStandardFont()` |
| [`_Writer.remember`](../backend/app/tender_docs/pdf_fill.py#L84) | — | `page.get_objects()`, `_key()` |
| [`_Writer.own_text`](../backend/app/tender_docs/pdf_fill.py#L90) | The page's original text pieces that are still there. | `page.get_objects()`, `_key()` |
| [`_Writer.drop`](../backend/app/tender_docs/pdf_fill.py#L101) | — | `_key()` |
| [`_Writer.close`](../backend/app/tender_docs/pdf_fill.py#L104) | — | `raw.FPDFFont_Close()` |
| [`_Writer._text_obj`](../backend/app/tender_docs/pdf_fill.py#L108) | — | `raw.FPDFPageObj_CreateTextObj()`, `ctypes.c_float()`, `raw.FPDFText_SetText()`, `_wide()` |
| [`_Writer._ink`](../backend/app/tender_docs/pdf_fill.py#L113) | — | `self._text_obj()`, `ctypes.c_float()`, `raw.FPDFPageObj_GetBounds()`, `raw.FPDFPageObj_Destroy()` |
| [`_Writer.width`](../backend/app/tender_docs/pdf_fill.py#L121) | How far the pen moves while printing text (spaces included). pdfium only reports the inked box, so measure "I&lt;text>I" and take away the width of "II". | `self._ink()` |
| [`_Writer.text`](../backend/app/tender_docs/pdf_fill.py#L128) | — | `self._text_obj()`, `raw.FPDFPageObj_SetFillColor()`, `math.cos()`, `math.sin()`, `raw.FPDFPageObj_Transform()`, `raw.FPDFPage_InsertObject()` |
| [`_Writer.clear`](../backend/app/tender_docs/pdf_fill.py#L146) | Paint a box: white to hide what's under it, or yellow for a highlight. | `raw.FPDFPageObj_CreateNewRect()`, `raw.FPDFPageObj_SetFillColor()`, `raw.FPDFPath_SetDrawMode()`, `raw.FPDFPage_InsertObject()` |
| [`_Writer.wrap`](../backend/app/tender_docs/pdf_fill.py#L156) | — | `text.split()`, `self.width()` |
| [`_render`](../backend/app/tender_docs/pdf_fill.py#L171) | — | `template.format()`, `FillError()` |
| [`_write`](../backend/app/tender_docs/pdf_fill.py#L179) | Place text at slot["at"] (x, baseline of the first line), wrapping inside "width". | `_write_one()` |
| [`_write_one`](../backend/app/tender_docs/pdf_fill.py#L190) | — | `_hanging()`, `writer.wrap()`, `writer.width()`, `FillError()`, `writer.text()` |
| [`_hanging`](../backend/app/tender_docs/pdf_fill.py#L227) | Wrap with a shorter first line. | `text.split()`, `writer.width()` |
| [`_replace`](../backend/app/tender_docs/pdf_fill.py#L247) | Swap an old figure on a text page for the new one; returns the line as reprinted. | `page.get_textpage()`, `writer.own_text()`, `id()`, `object_text()`, `o.get_bounds()`, `o.get_matrix()`, … |
| [`_is_highlight`](../backend/app/tender_docs/pdf_fill.py#L318) | — | `ctypes.c_uint()`, `raw.FPDFPageObj_GetFillColor()`, `obj.get_bounds()` |
| [`_norm_chars`](../backend/app/tender_docs/pdf_fill.py#L334) | — | — |
| [`_reading_order`](../backend/app/tender_docs/pdf_fill.py#L338) | The page's own text pieces line by line (top to bottom), left to right in a line. | `page.get_textpage()`, `writer.own_text()`, `object_text()`, `obj.get_bounds()`, `obj.get_matrix()`, `pieces.sort()`, … |
| [`_rewrite`](../backend/app/tender_docs/pdf_fill.py#L371) | Every place the old text (slot "find") is on this page, rewritten as text. | `_reading_order()`, `_norm_chars()`, `joined.find()`, `obj.get_bounds()`, `obj.get_matrix()`, `f'{prefix}{suffix}'.encode()`, … |
| [`_pages_with`](../backend/app/tender_docs/pdf_fill.py#L449) | — | `_norm_chars()` |
| [`fill_pdf`](../backend/app/tender_docs/pdf_fill.py#L458) | — | `pdfium.PdfDocument()`, `_Writer()`, `_pages_with()`, `FillError()`, `expanded.extend()`, `writer.remember()`, … |
| [`_drop_ops`](../backend/app/tender_docs/pdf_fill.py#L543) | Delete the n-th text-drawing commands of pages, as recorded by the writer. | `PdfReader()`, `io.BytesIO()`, `PdfWriter()`, `page.get_contents()`, `FillError()`, `repr()`, … |
| [`_restore_fonts`](../backend/app/tender_docs/pdf_fill.py#L576) | pdfium replaces a rewritten page's font list with its own, dropping fonts the page's original drawing still names (harmless on screen, but strict PDF checkers complain). | `PdfReader()`, `io.BytesIO()`, `PdfWriter()`, `old_fonts.get_object()`, `resources.setdefault()`, `NameObject()`, … |
| [`pdf_text`](../backend/app/tender_docs/pdf_fill.py#L605) | Text of each page (for checking what was written). | `pdfium.PdfDocument()`, `pdf.close()` |

## tender_docs/schedule.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_Pages.__init__`](../backend/app/tender_docs/schedule.py#L43) | — | `self.new_page()` |
| [`_Pages.page`](../backend/app/tender_docs/schedule.py#L50) | — | — |
| [`_Pages.new_page`](../backend/app/tender_docs/schedule.py#L53) | — | `self.pdf.new_page()`, `self.header()` |
| [`_Pages.room`](../backend/app/tender_docs/schedule.py#L57) | — | — |
| [`_Pages.text`](../backend/app/tender_docs/schedule.py#L60) | — | `self.writer.text()` |
| [`_Pages.right`](../backend/app/tender_docs/schedule.py#L63) | — | `self.text()`, `self.writer.width()` |
| [`_Pages.centre`](../backend/app/tender_docs/schedule.py#L67) | — | `self.text()`, `self.writer.width()` |
| [`_Pages.hline`](../backend/app/tender_docs/schedule.py#L71) | — | `self.writer.clear()` |
| [`_Pages.vline`](../backend/app/tender_docs/schedule.py#L74) | — | `self.writer.clear()` |
| [`_Pages.wrap`](../backend/app/tender_docs/schedule.py#L77) | — | `text.splitlines()`, `lines.extend()`, `self.writer.wrap()` |
| [`_cells`](../backend/app/tender_docs/schedule.py#L84) | Each cell's lines. values: (text, align) per column. | `pen.wrap()` |
| [`_table_rows`](../backend/app/tender_docs/schedule.py#L93) | Rows under the page header; a row too tall for what is left continues on the next page. | `_cells()`, `pen.room()`, `_close_columns()`, `pen.new_page()`, `pen.right()`, `pen.centre()`, … |
| [`_close_columns`](../backend/app/tender_docs/schedule.py#L131) | Column lines from the header down to where the pen stopped, and a line under it. | `pen.vline()`, `pen.hline()` |
| [`_memorandum_header`](../backend/app/tender_docs/schedule.py#L139) | — | — |
| [`_memorandum_header.header`](../backend/app/tender_docs/schedule.py#L140) | — | `pen.right()`, `pen.centre()`, `pen.wrap()`, `pen.text()`, `pen.hline()`, `pen.vline()`, … |
| [`_footer`](../backend/app/tender_docs/schedule.py#L171) | — | `pen.text()`, `pen.centre()`, `pen.right()` |
| [`_spec_header`](../backend/app/tender_docs/schedule.py#L177) | — | — |
| [`_spec_header.header`](../backend/app/tender_docs/schedule.py#L178) | — | `pen.centre()`, `pen.writer.width()`, `pen.hline()`, `pen.right()`, `pen.text()`, `pen.wrap()` |
| [`_schedule_b`](../backend/app/tender_docs/schedule.py#L208) | — | `_Pages()`, `_memorandum_header()`, `figure()`, `rate_words()`, `_table_rows()`, `total()`, … |
| [`_specifications`](../backend/app/tender_docs/schedule.py#L252) | — | `_Pages()`, `_spec_header()`, `_table_rows()` |
| [`draw_estimate_pages`](../backend/app/tender_docs/schedule.py#L266) | Schedule B (and the specifications, if any row has one) as a separate PDF. | `pdfium.PdfDocument.new()`, `_Writer()`, `_schedule_b()`, `_specifications()`, `writer.text()`, `math.radians()`, … |
| [`splice`](../backend/app/tender_docs/schedule.py#L297) | base with insert's pages placed after page `after_page` (1-based). | `pdfium.PdfDocument()`, `pdf.import_pages()`, `io.BytesIO()`, `pdf.save()`, `extra.close()`, `pdf.close()`, … |
| [`pick_pages`](../backend/app/tender_docs/schedule.py#L312) | A new PDF of some pages of source (1-based). | `pdfium.PdfDocument()`, `pdfium.PdfDocument.new()`, `pdf.import_pages()`, `io.BytesIO()`, `pdf.save()`, `src.close()`, … |

## tender_docs/template.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`TenderTemplate.key`](../backend/app/tender_docs/template.py#L76) | — | — |
| [`TenderTemplate.field`](../backend/app/tender_docs/template.py#L79) | — | — |
| [`TenderTemplate.old_tender`](../backend/app/tender_docs/template.py#L83) | Details of the tender the blanks were made from; no document may print them. | — |
| [`TenderTemplate.slots`](../backend/app/tender_docs/template.py#L87) | The document's slots with shared blocks ("use: notice_page_1") expanded. | `out.extend()` |
| [`TenderTemplate.blank`](../backend/app/tender_docs/template.py#L97) | — | — |
| [`templates_dir`](../backend/app/tender_docs/template.py#L101) | — | `Path()`, `get_settings()` |
| [`load_tender_template`](../backend/app/tender_docs/template.py#L106) | key = "&lt;id>_v&lt;version>", e.g. "south_mumbai_b1_v1". | `re.fullmatch()`, `templates_dir()`, `path.is_file()`, `yaml.safe_load()`, `path.read_text()`, `FieldDef()`, … |
| [`_steps`](../backend/app/tender_docs/template.py#L148) | The form's steps. | `StepDef()`, `listed.count()`, `ValueError()` |
| [`list_tender_templates`](../backend/app/tender_docs/template.py#L166) | — | `templates_dir()`, `root.is_dir()`, `load_tender_template()`, `root.iterdir()`, `p.is_dir()` |

## tender_docs/values.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`parse_amount`](../backend/app/tender_docs/values.py#L30) | — | `Decimal()`, `value.is_finite()` |
| [`indian`](../backend/app/tender_docs/values.py#L37) | 3500604 -> "35,00,604"; 1234.5 -> "1,234.50" (Indian grouping: 3 digits, then 2s). | `groups.insert()` |
| [`_below_thousand`](../backend/app/tender_docs/values.py#L53) | — | — |
| [`in_words`](../backend/app/tender_docs/values.py#L65) | 35100 -> "Thirty Five Thousand One Hundred Only" (crore / lakh / thousand). | `_below_thousand()` |
| [`parse_datetime`](../backend/app/tender_docs/values.py#L82) | — | `datetime.fromisoformat()` |
| [`tidy`](../backend/app/tender_docs/values.py#L91) | Formatting only, never a new value: "4 months" -> "4 Months". | `re.sub()`, `_PERIOD.match()` |
| [`work_title`](../backend/app/tender_docs/values.py#L100) | — | — |
| [`printable`](../backend/app/tender_docs/values.py#L109) | Every token a slot's text can use, e.g. {"estimated_cost": "35,00,604", ...}. | `parse_amount()`, `indian()`, `in_words()`, `f'{amount:.2f}'.removesuffix()`, `re.fullmatch()`, `months.isdigit()`, … |
| [`_latin1`](../backend/app/tender_docs/values.py#L178) | — | `text.encode()` |
| [`check_values`](../backend/app/tender_docs/values.py#L186) | (errors by field, warnings). | `parse_items()`, `_latin1()`, `text.split()`, `dict.fromkeys()`, `re.fullmatch()`, `parse_amount()`, … |

## tender_docs/xls_fill.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`XlsFillError.__init__`](../backend/app/tender_docs/xls_fill.py#L39) | — | `super()` |
| [`_records`](../backend/app/tender_docs/xls_fill.py#L51) | (type, offset of data, length) of every record, in order. | `struct.unpack_from()` |
| [`_strings`](../backend/app/tender_docs/xls_fill.py#L61) | Locate every shared string's characters inside the stream (globals SST + CONTINUEs). | `struct.unpack_from()`, `advance_if_needed()`, `_String()`, `skip()` |
| [`_strings.advance_if_needed`](../backend/app/tender_docs/xls_fill.py#L74) | — | — |
| [`_strings.skip`](../backend/app/tender_docs/xls_fill.py#L80) | — | `advance_if_needed()` |
| [`_first_sheet_cells`](../backend/app/tender_docs/xls_fill.py#L119) | (row, col) -> (record type, data offset) for the first worksheet. | `struct.unpack_from()` |
| [`_all_sst_uses`](../backend/app/tender_docs/xls_fill.py#L135) | — | `struct.unpack_from()` |
| [`_rk`](../backend/app/tender_docs/xls_fill.py#L144) | Excel's compact number form, if the value fits it exactly (else None). | — |
| [`fill_xls`](../backend/app/tender_docs/xls_fill.py#L152) | — | `tempfile.TemporaryDirectory()`, `Path()`, `path.write_bytes()`, `olefile.OleFileIO()`, `bytearray()`, `ole.openstream()`, … |
| [`read_cells`](../backend/app/tender_docs/xls_fill.py#L228) | Values of the first sheet's cells, read back with an independent reader (xlrd). | `xlrd.open_workbook()`, `book.sheet_by_index()`, `sheet.cell_value()` |
| [`has_macros`](../backend/app/tender_docs/xls_fill.py#L235) | — | `olefile.OleFileIO()`, `io.BytesIO()`, `ole.exists()` |

## worker/tasks.py

| Definition | API or source note | Selected calls |
| --- | --- | --- |
| [`_run`](../backend/app/worker/tasks.py#L26) | — | `create_async_engine()`, `get_settings()`, `run_job()`, `async_sessionmaker()`, `Storage()`, `CeleryJobQueue()`, … |
| [`run_job_task`](../backend/app/worker/tasks.py#L41) | — | `asyncio.run()`, `_run()`, `uuid.UUID()` |
| [`_unfinished`](../backend/app/worker/tasks.py#L45) | — | `create_async_engine()`, `get_settings()`, `async_sessionmaker()`, `unfinished_jobs()`, `engine.dispose()` |
| [`continue_unfinished`](../backend/app/worker/tasks.py#L55) | A worker that was stopped (a restart, a power cut) leaves its jobs behind: start them again. | `asyncio.run()`, `_unfinished()`, `run_job_task.delay()`, `log.exception()` |
