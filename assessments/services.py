"""
Configurable Internal Marks Calculation Service.

Uses Decimal-safe arithmetic and supports per-subject:
  - Calculation Method: WEIGHTED_PERCENTAGE | DIRECT_SUM | SCALED_SUM
  - Missing Mark Policy: EXCLUDE_PENDING | MARK_INCOMPLETE | TREAT_AS_ZERO
  - Rounding Rule: TWO_DECIMALS | NEAREST_INT | CEIL | FLOOR

Clearly distinguishes between raw marks, assessment percentages, weighted
contributions, and final internal marks.
"""

from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP

from academics.models import Subject
from assessments.models import Assessment, InternalMark


def apply_rounding(value, rounding_rule):
    """Apply the subject's configured rounding rule using Decimal arithmetic."""
    if value is None:
        return None
    val = Decimal(str(value))
    if rounding_rule == Subject.RoundingRule.NEAREST_INT:
        return val.quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    if rounding_rule == Subject.RoundingRule.CEIL:
        return val.quantize(Decimal('1'), rounding=ROUND_CEILING)
    if rounding_rule == Subject.RoundingRule.FLOOR:
        return val.quantize(Decimal('1'), rounding=ROUND_FLOOR)
    return val.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def validate_subject_assessment_rules(subject):
    """
    Validate mathematical consistency of a subject's configured assessments.
    Returns a dict with is_valid, warnings (list), total_weightage, total_max_marks.
    """
    contributing = list(subject.assessments.filter(contributes_to_final=True))
    warnings = []
    total_weight = sum((a.weightage_percentage for a in contributing), Decimal('0.00'))
    total_max = sum((a.maximum_marks for a in contributing), Decimal('0.00'))

    if not contributing:
        warnings.append('No contributing assessments configured yet for this subject.')
    elif subject.calculation_method == Subject.CalculationMethod.WEIGHTED_PERCENTAGE:
        if total_weight > Decimal('100.00'):
            warnings.append(f'Total weightage ({total_weight}%) exceeds 100%.')
        elif total_weight < Decimal('100.00'):
            warnings.append(
                f'Total contributing weightage is currently {total_weight}% (expected 100% for full scale).'
            )
    elif subject.calculation_method == Subject.CalculationMethod.DIRECT_SUM:
        if total_max > subject.maximum_internal_marks:
            warnings.append(
                f'Sum of assessment maximums ({total_max}) exceeds subject maximum internal marks '
                f'({subject.maximum_internal_marks}).'
            )
        elif total_max < subject.maximum_internal_marks:
            warnings.append(
                f'Sum of assessment maximums ({total_max}) is below subject maximum internal marks '
                f'({subject.maximum_internal_marks}).'
            )

    is_valid = (
        total_weight <= Decimal('100.00')
        if subject.calculation_method == Subject.CalculationMethod.WEIGHTED_PERCENTAGE
        else True
    )
    if subject.calculation_method == Subject.CalculationMethod.DIRECT_SUM and total_max > subject.maximum_internal_marks:
        is_valid = False

    return {
        'is_valid': is_valid,
        'warnings': warnings,
        'total_weightage': total_weight,
        'total_max_marks': total_max,
        'contributing_count': len(contributing),
    }


def calculate_student_subject_internal_marks(student, subject, published_only=False):
    """
    Compute detailed internal marks breakdown for one student in one subject.

    When published_only=True (for Student portal), unpublished or draft marks are
    hidden and reported as 'Pending' rather than silently treated as zero unless
    the subject's policy explicitly specifies TREAT_AS_ZERO.
    """
    assessments = list(subject.assessments.order_by('display_order', 'id'))
    marks_qs = InternalMark.objects.filter(student=student, subject=subject).select_related('assessment')
    marks_by_assessment = {m.assessment_id: m for m in marks_qs}

    assessment_details = []
    contributing_total = 0
    contributing_available = 0
    pending_count = 0

    weighted_pct_sum = Decimal('0.00')
    direct_raw_sum = Decimal('0.00')
    available_max_sum = Decimal('0.00')
    all_contributing_max_sum = Decimal('0.00')

    for assessment in assessments:
        mark_obj = marks_by_assessment.get(assessment.id)
        is_visible = False
        if mark_obj is not None:
            if published_only:
                is_visible = (
                    mark_obj.publication_status == Assessment.PublicationStatus.PUBLISHED
                    and assessment.publication_status == Assessment.PublicationStatus.PUBLISHED
                )
            else:
                is_visible = True

        raw_marks = mark_obj.marks_obtained if is_visible else None
        assessment_pct = None
        weighted_contribution_pct = None
        weighted_contribution_marks = None

        if assessment.contributes_to_final:
            contributing_total += 1
            all_contributing_max_sum += assessment.maximum_marks

        if raw_marks is not None and assessment.maximum_marks > 0:
            assessment_pct = (
                (raw_marks / assessment.maximum_marks) * Decimal('100')
            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

            if assessment.contributes_to_final:
                contributing_available += 1
                available_max_sum += assessment.maximum_marks
                direct_raw_sum += raw_marks

                if subject.calculation_method == Subject.CalculationMethod.WEIGHTED_PERCENTAGE:
                    # Assessment Percentage * (Weightage / 100) => contribution in percentage points
                    weighted_contribution_pct = (
                        (raw_marks / assessment.maximum_marks) * assessment.weightage_percentage
                    ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                    weighted_pct_sum += (raw_marks / assessment.maximum_marks) * assessment.weightage_percentage
                    weighted_contribution_marks = (
                        ((raw_marks / assessment.maximum_marks) * assessment.weightage_percentage / Decimal('100'))
                        * subject.maximum_internal_marks
                    ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        else:
            if assessment.contributes_to_final:
                pending_count += 1

        assessment_details.append(
            {
                'assessment': assessment,
                'mark_obj': mark_obj if is_visible else None,
                'raw_marks': raw_marks,
                'maximum_marks': assessment.maximum_marks,
                'weightage_percentage': assessment.weightage_percentage,
                'assessment_pct': assessment_pct,
                'weighted_contribution_pct': weighted_contribution_pct,
                'weighted_contribution_marks': weighted_contribution_marks,
                'is_pending': raw_marks is None,
                'is_published': (
                    mark_obj is not None
                    and mark_obj.publication_status == Assessment.PublicationStatus.PUBLISHED
                    and assessment.publication_status == Assessment.PublicationStatus.PUBLISHED
                ),
            }
        )

    # Calculate final internal marks according to subject rules & missing mark policy
    final_marks = None
    status_label = 'Pending'
    status_code = 'PENDING'

    if contributing_total == 0:
        status_label = 'No Assessments Configured'
        status_code = 'NO_CONFIG'
    elif contributing_available == 0 and subject.missing_mark_policy != Subject.MissingMarkPolicy.TREAT_AS_ZERO:
        status_label = 'Pending Publication' if published_only else 'Not Entered'
        status_code = 'PENDING'
    elif pending_count > 0 and subject.missing_mark_policy == Subject.MissingMarkPolicy.MARK_INCOMPLETE:
        status_label = f'Incomplete ({pending_count} pending)'
        status_code = 'INCOMPLETE'
    else:
        # Compute numeric final internal marks
        if subject.calculation_method == Subject.CalculationMethod.WEIGHTED_PERCENTAGE:
            raw_final = (weighted_pct_sum / Decimal('100')) * subject.maximum_internal_marks
        elif subject.calculation_method == Subject.CalculationMethod.DIRECT_SUM:
            raw_final = direct_raw_sum
        else:  # SCALED_SUM
            denom = (
                all_contributing_max_sum
                if subject.missing_mark_policy == Subject.MissingMarkPolicy.TREAT_AS_ZERO
                else available_max_sum
            )
            if denom > 0:
                raw_final = (direct_raw_sum / denom) * subject.maximum_internal_marks
            else:
                raw_final = Decimal('0.00')

        if raw_final > subject.maximum_internal_marks:
            raw_final = subject.maximum_internal_marks
        final_marks = apply_rounding(raw_final, subject.rounding_rule)

        if pending_count > 0:
            status_label = f'Provisional ({pending_count} pending)'
            status_code = 'PROVISIONAL'
        else:
            status_label = 'Final'
            status_code = 'FINAL'

    final_percentage = None
    if final_marks is not None and subject.maximum_internal_marks > 0:
        final_percentage = (
            (final_marks / subject.maximum_internal_marks) * Decimal('100')
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    return {
        'subject': subject,
        'assessments': assessment_details,
        'final_marks': final_marks,
        'maximum_internal_marks': subject.maximum_internal_marks,
        'final_percentage': final_percentage,
        'status_label': status_label,
        'status_code': status_code,
        'pending_count': pending_count,
        'contributing_total': contributing_total,
        'contributing_available': contributing_available,
    }
