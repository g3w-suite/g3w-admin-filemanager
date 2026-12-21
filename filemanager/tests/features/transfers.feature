@backend
Feature: Transferring files without losing data
  Background:
    Given an isolated file manager

  Scenario: Block symlinks leading outside the root
    Given files linked to targets outside the root
    When the root is listed and its folder tree is requested
    Then external links are not listed or accessible

  Scenario: Copy folders without following external symlinks
    Given a source folder containing an external symlink
    When the folder is copied to the destination
    Then the external symlink is preserved but its target is hidden
    When an internal symlink in the copy is deleted
    Then its target folder remains

  Scenario: Copy and move entries without creating directory cycles
    Given a nested source folder with a file and an empty destination
    When the source is moved into its child or copied into itself
    Then both transfers are rejected as unsafe
    When the nested file is copied to the destination
    Then both the original and the copy exist
    When the nested folder is moved to the destination
    Then the original folder is gone and the moved file exists

  Scenario: Check every conflict before moving multiple files
    Given two source files and a conflicting destination file
    When both files are moved without overwriting
    Then the transfer is rejected because a destination exists
    And the first source remains without a destination copy

  Scenario: Assign distinct names to same-named files copied together
    Given two folders each containing a different "item.txt"
    When both items are copied using automatic renaming
    Then the destination contains both uniquely named items

  Scenario Outline: Restore all files after a failed batch commit
    Given two source files and two destination files with older content
    When the second batch <mode> fails during installation
    Then the transfer reports failure
    And all source and destination contents are restored
    And no transfer backups remain

    Examples:
      | mode |
      | copy |
      | move |

  Scenario: Keep source backups when batch rollback fails
    Given two source files and an empty destination
    When a batch move and restoration of the first source fail
    Then the transfer reports incomplete restoration
    And the original source is retained in a logged backup
    And the second source remains and the first destination is absent

  Scenario: Restore overwritten folders after a failed batch move
    Given source and destination folders with different files and a second source file
    When the batch folder move fails during installation
    Then both folders and the second source file retain their original contents

  Scenario: Reject multi-file transfers on non-filesystem storage
    Given two source files in an in-memory storage
    When both in-memory files are moved
    Then the operation is rejected as unsupported
    And both in-memory source files remain without destination copies

  Scenario Outline: Restore sources after a batch staging failure
    Given two source files and an empty destination
    When batch staging fails with "<failure>"
    Then the staging failure is reported
    And both source files remain without destination copies
    And no transfer backups remain

    Examples:
      | failure    |
      | disk full  |
      | unexpected |

  Scenario: Remove temporary backups after a successful batch move
    Given two source files and an empty destination
    When both files are moved successfully
    Then both destination files contain their original content
    And both source files are gone
    And no transfer backups remain

  Scenario: Preserve symlinks in a batch move only when their targets remain safe
    Given a source symlink to another folder inside the root
    When the symlink and a file are moved together
    Then the moved symlink still points to the original target
    When a relative symlink would escape after the move
    Then the batch move is rejected and the sources remain

  Scenario: Distinguish a completed transfer from a cleanup failure
    Given two source files and an empty destination
    When batch cleanup fails after a move
    Then the transfer reports completion despite cleanup failure
    And both destination files contain their original content
    And source recovery backups remain

  Scenario: Reject overlapping transfer sources and targets
    Given overlapping source and destination folders
    When overlapping entries are moved with overwrite
    Then all overlapping transfers are rejected
    And the source and destination contents are unchanged

  Scenario: Preserve originals when an overwrite copy fails
    Given a source and destination file with different contents
    When an overwrite copy fails
    Then the destination file still contains "original"
    When the source file is moved with overwrite
    Then the destination contains the new file and the source is gone
    When an existing folder is overwritten by another folder
    Then only the new folder contents remain
    When a folder is copied over its own ancestor
    Then the transfer is rejected as unsafe

  Scenario: Restore the destination when overwrite installation fails
    Given a source and destination file with different contents
    When installation of an overwrite copy fails
    Then the destination file still contains "original"

  Scenario: Keep the destination backup when overwrite rollback fails
    Given a source and destination file with different contents
    When installation and rollback of an overwrite copy fail
    Then the overwrite error identifies the remaining backup
    And the overwrite backup contains "original"
    And the source file still contains "new"

  Scenario: Keep the destination backup if source removal fails after a move
    Given a source and destination file with different contents
    When removal of the source fails during an overwrite move
    Then the overwrite error identifies the remaining backup
    And the overwrite backup contains "original"
    And the destination file still contains "new"

  Scenario: Preserve permissions when editing or overwriting a file
    Given "report.txt" has POSIX permissions 0644
    When the file is edited and overwritten by an upload
    Then its POSIX permissions are still 0644
