-- Super Admin can now act on cases district-wide. SUPER_ADMIN_READONLY stays valid
-- for view-only accounts; only the built-in superadmin account is upgraded.
ALTER TABLE officer_accounts DROP CONSTRAINT IF EXISTS officer_accounts_role_check;
ALTER TABLE officer_accounts ADD CONSTRAINT officer_accounts_role_check
    CHECK (role IN ('OFFICER', 'SUPER_ADMIN', 'SUPER_ADMIN_READONLY', 'RESOLVING_OFFICER'));

ALTER TABLE officer_accounts DROP CONSTRAINT IF EXISTS chk_super_admin_scope;
ALTER TABLE officer_accounts ADD CONSTRAINT chk_super_admin_scope CHECK (
    (role IN ('SUPER_ADMIN', 'SUPER_ADMIN_READONLY', 'RESOLVING_OFFICER') AND department_id IS NULL AND taluka_scope IS NULL)
    OR (role = 'OFFICER' AND department_id IS NOT NULL)
);

UPDATE officer_accounts SET role = 'SUPER_ADMIN'
WHERE username = 'superadmin' AND role = 'SUPER_ADMIN_READONLY';
