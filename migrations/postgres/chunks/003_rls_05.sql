DROP POLICY IF EXISTS p_student_scoped ON public.erp_exam_report_cards; CREATE POLICY p_student_scoped ON public.erp_exam_report_cards FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_seating ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_seating; CREATE POLICY p_academic_scoped ON public.erp_exam_seating FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_registration_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_reg_policy ON public.erp_registration_history; CREATE POLICY p_reg_policy ON public.erp_registration_history FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'anon') WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) = 'anon');

ALTER TABLE public.erp_student_attendance ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_attendance; CREATE POLICY p_student_scoped ON public.erp_student_attendance FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_student_progress_notes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_progress_notes; CREATE POLICY p_student_scoped ON public.erp_student_progress_notes FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asset_discrepancies ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_discrepancies; CREATE POLICY p_office_ops ON public.erp_asset_discrepancies FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_attendance_corrections ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_attendance_corrections; CREATE POLICY p_student_scoped ON public.erp_attendance_corrections FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_marks_audit_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.erp_marks_audit_history; CREATE POLICY p_erp_default ON public.erp_marks_audit_history FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));
