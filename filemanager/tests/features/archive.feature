@backend
Feature: Extracting archives safely
  Background:
    Given an isolated file manager

  Scenario: Extract and overwrite a ZIP file
    Given a ZIP archive containing "nested/readme.txt" with content "hello"
    And the archive is stored in a subfolder
    When the archive is extracted
    Then "folder/nested/readme.txt" contains "hello"
    And the extracted entry is reported as "folder/nested/readme.txt"
    When the archive is extracted again without overwriting
    Then extraction is rejected because the file exists
    When "folder/nested/readme.txt" is changed to "old"
    And the archive is extracted with overwriting
    Then "folder/nested/readme.txt" contains "hello"
    And the extracted entry is reported as "folder/nested/readme.txt"

  Scenario: Reject a ZIP entry outside the destination
    Given a ZIP archive containing "../escape.txt" with content "bad"
    And the archive is stored in a subfolder
    When the archive is extracted
    Then extraction is rejected as an unsafe path
    And no file is created outside the destination

  Scenario: Reject conflicting file and directory names in a ZIP
    Given a ZIP archive containing a file and a child of that file
    When the archive is extracted
    Then extraction is rejected as an unsafe path

  Scenario Outline: Reject archive entries with Windows drive prefixes
    Given a <format> archive containing "nested/D:escape.txt" with content "bad"
    When the archive is extracted
    Then extraction is rejected as an unsafe path
    And "nested" does not exist

    Examples:
      | format |
      | ZIP    |
      | TAR    |
      | 7Z     |

  Scenario Outline: Reject Windows and network archive paths on every platform
    When the archive entry name "<name>" is validated
    Then the entry name is rejected as an unsafe path

    Examples:
      | name                       |
      | D:../escape.txt            |
      | nested/D:escape.txt        |
      | D:/escape.txt              |
      | //server/share/escape.txt  |
      | \\server\share\escape.txt  |

  Scenario: Allow a colon that is not a drive prefix
    When the archive entry name "nested/report:2026.txt" is validated
    Then the validated entry name is "nested/report:2026.txt"

  Scenario: Refuse extraction through a staging symlink
    Given a staging directory with a symlink outside it
    When a staging path through the symlink is validated
    Then the staging path is rejected as unsafe

  Scenario Outline: Extract supported archive formats
    Given a <format> archive containing "<name>" with content "archive content"
    When the archive is extracted
    Then "<output>" contains "archive content"
    And the extracted entry is reported as "<output>"

    Examples:
      | format | name                 | output               |
      | TAR.GZ | nested/from-tar.txt  | nested/from-tar.txt  |
      | GZ     | single.txt           | single.txt           |
      | 7Z     | nested/from-7z.txt   | nested/from-7z.txt   |

  Scenario Outline: Preserve empty directories when extracting archives
    Given a <format> archive containing the empty directory "empty/nested"
    When the archive is extracted
    Then "empty/nested" is a directory

    Examples:
      | format |
      | ZIP    |
      | TAR    |
      | 7Z     |

  Scenario: Do not replace a file with an extracted directory
    Given a ZIP archive containing the empty directory "occupied/nested"
    And a file "occupied" with content "original"
    When the archive is extracted
    Then extraction is rejected because the file exists
    And "occupied" contains "original"

  Scenario: Restore overwritten files when extraction fails
    Given existing files "a.txt" and "b.txt" and a ZIP with replacements
    When extraction fails while installing "b.txt"
    Then the extraction reports a disk failure
    And "a.txt" contains "old a.txt"
    And "b.txt" contains "old b.txt"
    And no extraction backups remain

  Scenario: Keep a backup when extraction rollback fails
    Given a file "a.txt" with content "original"
    And a ZIP archive containing "a.txt" with content "new"
    When extraction and restoration both fail
    Then the extraction error identifies the remaining backup
    And the extraction backup contains "original"

  Scenario: Do not overwrite a file created concurrently
    Given a ZIP archive containing "a.txt" with content "archive"
    When another process creates "a.txt" during extraction
    Then extraction is rejected because the file exists
    And "a.txt" contains "concurrent"
