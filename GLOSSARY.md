# Dotfile Helper Vocabulary

## Language

**Sorted listing family**:
The related `ls-by-size`, `ls-by-name`, `ls-by-time`, and `ls-by-extension` commands for ordering directory entries, together with `ls-tree`, `ls-dirs`, and `ls-files` for structural and filtered views.

**Listing time**:
The last modification time of an entry, used by `ls-by-time`.
_Avoid_: Creation time, access time

**Automatic listing paging**:
A listing view that stays directly visible when it fits on one terminal screen and allows navigation when it exceeds that screen.

**Directory picker recency**:
The last modification time of the directory being entered, including the directory referred to by a symbolic link. Changes to its direct entries can update this time; editing an existing file's contents need not.
_Avoid_: Creation time, newest descendant modification

**Directory picker name**:
The directory's own name, excluding ancestor paths and descriptive attributes displayed alongside it.

**Directory picker metadata**:
Descriptive attributes shown alongside a directory's name to help choose it, separate from the name used for searching.

**Profile**:
A named, opt-in group of `daily-update` inventory entries, such as `cubrid`, that a machine enables for upkeep. On each machine a profile is enabled, disabled, or undetermined; only enabled profiles run. Profiles gate upkeep, never collection protection.
_Avoid_: Feature, group, machine role

**Project Candidate**:
A visible, non-ignored directory between one level and the configured maximum depth beneath a search root. It does not need a project marker or version-control metadata, and discovery does not follow directory symlinks.
_Avoid_: Repository, Git repository

**Search Root**:
An explicit top-level directory beneath which project candidates are discovered. The default roots are `~/gh`, `~/temp`, and `~/tmp`; `FIND_PROJECT_ROOTS` replaces them.
_Avoid_: Project directory
