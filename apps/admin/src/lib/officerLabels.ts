/** Responsibility names share the existing OFFICER permission boundary. */
export const DEPARTMENT_LEVELS = [
  { level: 'DUTY', label: 'Duty Officer', prefix: 'officer' },
  { level: 'SUPERVISOR', label: 'Supervisor', prefix: 'supervisor' },
  { level: 'SENIOR', label: 'Senior Officer', prefix: 'senior' },
] as const

export function departmentRoleLabel(level?: string | null): string {
  return DEPARTMENT_LEVELS.find(item => item.level === level)?.label ?? 'Duty Officer'
}
