ALTER TABLE policy_versions DROP CONSTRAINT IF EXISTS policy_versions_version_check;
ALTER TABLE policy_versions ADD CONSTRAINT policy_versions_version_check
    CHECK (version ~ '^V([2-9]|[1-9][0-9]{1,5})$');
ALTER TABLE policy_import_runs DROP CONSTRAINT IF EXISTS policy_import_runs_version_check;
ALTER TABLE policy_import_runs ADD CONSTRAINT policy_import_runs_version_check
    CHECK (version ~ '^V([2-9]|[1-9][0-9]{1,5})$');
