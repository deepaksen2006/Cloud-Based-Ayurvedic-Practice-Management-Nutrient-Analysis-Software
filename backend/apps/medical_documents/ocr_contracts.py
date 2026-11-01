"""Strict local adapter for the observed Phase 2 OCRResponse; all text is untrusted."""
from datetime import date
import json
import math
import re

from .ocr_client import OCRFailure
from .validators import DOCUMENT_TYPES

FIELDS = {'patient_name', 'hospital_name', 'doctor_name', 'document_date', 'report_date', 'order_date',
          'sample_collection_date', 'admission_date', 'discharge_date', 'document_time', 'report_time',
          'order_time', 'sample_collection_time', 'report_id', 'lab_id'}
LAB = {'test_name', 'category', 'result', 'unit', 'reference_range', 'reported_flag', 'status',
       'sample_type', 'collection_date', 'method', 'notes', 'source_text'}
MEDICATION = {'medicine_name_and_instructions', 'strength', 'dosage', 'frequency', 'duration', 'route'}
TOP = {'filename', 'document_type', 'fields', 'timeline', 'lab_results', 'clinical_information', 'medications',
       'vitals', 'diagnostic_reports', 'pages', 'raw_text', 'warnings', 'review_required', 'verified'}
PAGE_STATUSES = {'success', 'text_extracted', 'no_text_detected', 'error', 'setup_required'}
CONTRACT_VERSION = 'vedocr-phase2-v1'  # local adapter revision, not an invented upstream header
INVALID_UNICODE = re.compile('[\x00\ud800-\udfff]')


def require(condition):
    if not condition:
        raise OCRFailure('ocr_invalid_response')


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result)
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError, RecursionError):
        raise OCRFailure('ocr_invalid_response') from None


def bounded_tree(root):
    remaining = 50000
    def visit(value, depth):
        nonlocal remaining
        remaining -= 1
        require(remaining >= 0 and depth <= 12)
        if isinstance(value, dict):
            require(len(value) <= 1000)
            for key, child in value.items():
                require(isinstance(key, str) and len(key) <= 200 and not INVALID_UNICODE.search(key))
                visit(child, depth + 1)
        elif isinstance(value, list):
            require(len(value) <= 2000)
            for child in value:
                visit(child, depth + 1)
        elif isinstance(value, str):
            require(len(value) <= 2097152 and not INVALID_UNICODE.search(value))
        else:
            require(value is None or type(value) in (bool, int, float))
            if type(value) in (int, float):
                try:
                    finite = math.isfinite(value)
                except OverflowError:
                    finite = False
                require(finite)
    visit(root, 0)


def string(value, maximum=2000, *, nonempty=False):
    require(type(value) is str and len(value) <= maximum and (not nonempty or bool(value.strip())))


def string_object(value, allowed, required=()):
    require(type(value) is dict and not set(value) - allowed and set(required) <= value.keys())
    for key, part in value.items():
        if part is not None:
            string(part, nonempty=key in required)
        else:
            require(key not in required)


def validate_result(raw, *, page_count):
    value = strict_json(raw)
    require(type(value) is dict and not set(value) - TOP and {'filename', 'document_type', 'fields'} <= value.keys())
    bounded_tree(value)
    string(value['filename'], 180, nonempty=True)
    require(value['document_type'] in DOCUMENT_TYPES and value['document_type'] != 'auto')
    string_object(value['fields'], FIELDS)
    value.setdefault('timeline', {})
    string_object(value['timeline'], {'date', 'date_source', 'confidence'})
    for key, allowed, required, limit in (('lab_results', LAB, ('test_name',), 1000),
                                          ('medications', MEDICATION, ('medicine_name_and_instructions',), 500)):
        rows = value.setdefault(key, [])
        require(type(rows) is list and len(rows) <= limit)
        for row in rows:
            string_object(row, allowed, required)
    for key in ('clinical_information', 'vitals', 'diagnostic_reports'):
        require(type(value.setdefault(key, {})) is dict)
    string(value.setdefault('raw_text', ''), 2097152)
    pages = value.setdefault('pages', [])
    require(type(pages) is list and len(pages) == page_count and 1 <= len(pages) <= 20)
    seen = set()
    for page in pages:
        require(type(page) is dict and not set(page) - {'page', 'engine', 'status', 'text'} and
                {'page', 'engine', 'status'} <= page.keys())
        number = page['page']
        require(type(number) is int and 1 <= number <= page_count and number not in seen)
        seen.add(number)
        string(page['engine'], 100, nonempty=True)
        require(type(page['status']) is str and page['status'] in PAGE_STATUSES)
        string(page.setdefault('text', ''), 2097152)
    warnings = value.setdefault('warnings', [])
    require(type(warnings) is list and len(warnings) <= 200)
    for warning in warnings:
        string(warning, 4000)
    for key in ('verified', 'review_required'):
        if key in value:
            require(type(value[key]) is bool)
    value['verified'], value['review_required'] = False, True
    # Keep unparsed date text, with a review warning; never fabricate or coerce it.
    date_values = [(k, v) for k, v in value['fields'].items() if k.endswith('_date')]
    date_values += [('timeline.date', value['timeline'].get('date'))]
    date_values += [('lab.collection_date', row.get('collection_date')) for row in value['lab_results']]
    for key, text in date_values:
        if not text:
            continue
        try:
            require(date.fromisoformat(text).isoformat() == text)
        except (ValueError, OCRFailure):
            warning = f'An unparsed {key} value requires comparison with the original.'
            if warning not in warnings:
                warnings.append(warning)
    useful = bool(value['raw_text'].strip() or any(page['text'].strip() for page in pages))
    if not useful and any(page['status'] == 'setup_required' for page in pages):
        raise OCRFailure('ocr_engine_unavailable', True)
    if not useful and any(page['status'] == 'error' for page in pages):
        raise OCRFailure('ocr_service_error', True)
    # No source text cannot substantiate populated medical fields.
    if not useful:
        require(not any(value['fields'].values()) and not any(value[key] for key in
            ('lab_results', 'medications', 'clinical_information', 'vitals', 'diagnostic_reports')))
        require(not value['timeline'].get('date'))
        status = 'no_readable_text'
    elif warnings or any(page['status'] in {'error', 'setup_required', 'no_text_detected'} for page in pages):
        status = 'completed_with_warnings'
    else:
        status = 'completed'
    return value, status
