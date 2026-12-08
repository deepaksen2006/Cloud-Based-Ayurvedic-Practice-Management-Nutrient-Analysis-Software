"""Deterministic report context from the authenticated, immutable input snapshot.

No OCR, retrieval text, diagnoses, or generated medical restrictions are accepted.
Patient-entered conditions and doctor instructions are self-reported, not verified.
"""
from copy import deepcopy

ALLERGY_METADATA_WARNING = ('Allergy filtering uses recorded ingredient/allergen metadata; '
                            'label accuracy and practitioner review remain necessary.')
LIST_FIELDS = ('allergies', 'food_intolerances', 'foods_to_avoid', 'health_conditions',
               'current_medicines', 'medicine_allergies', 'medication_restrictions', 'doctor_restrictions')
PROFILE_FIELDS = ('name', 'age', 'date_of_birth', 'gender', 'height_cm', 'weight_kg',
                  'dietary_preference', 'goal', 'activity_level', 'pregnancy_information')


def recorded(value):
    if not isinstance(value, list):
        return {'status': 'unknown', 'values': None}
    values = list(dict.fromkeys(v.strip() for v in value if isinstance(v, str) and v.strip()))
    return {'status': 'recorded' if values else 'none_recorded', 'values': values}


def report_context(profile, assessment=None):
    context = {'schema_version': 1, 'source': 'saved_patient_profile',
               'profile': {k: deepcopy(profile.get(k)) for k in PROFILE_FIELDS},
               'safety': {k: recorded(profile.get(k)) for k in LIST_FIELDS},
               'medical_information_status': 'Patient-reported; not clinically verified. Unverified OCR is not used.',
               'assessment': deepcopy(assessment or {}), 'foods_to_avoid': [], 'dietary_restrictions': []}
    # Free-text clinical instructions (e.g. "low salt") remain verbatim in
    # safety/health considerations. Do not turn them into invented forbidden foods.
    for field, basis in (('allergies', 'Recorded food allergy'), ('food_intolerances', 'Recorded food intolerance'),
                         ('foods_to_avoid', 'Patient-recorded avoidance')):
        for value in context['safety'][field]['values'] or []:
            context['foods_to_avoid'].append({'item': value, 'basis': basis, 'source': 'patient_profile.' + field})
    preference = str(profile.get('dietary_preference') or '').strip()
    if preference.lower() in ('vegetarian', 'vegan'):
        context['dietary_restrictions'].append(preference)
    context['information_not_provided'] = [k for k,v in context['safety'].items() if v['status'] == 'unknown']
    context['information_not_provided'] += [k for k,v in context['profile'].items() if v is None or v == '']
    return context


def attach_context(diet, profile, assessment=None):
    """Rebuild context rather than trusting an AI-generated claim about the patient."""
    result = deepcopy(diet)
    context = report_context(profile, assessment)
    result.update(patient_context=context, foods_to_avoid=context['foods_to_avoid'],
                  dietary_restrictions=context['dietary_restrictions'])
    return result
