@backend
Feature: Managing files and folders
  Background:
    Given an isolated file manager

  Scenario Outline: Reject unsafe and hidden paths
    When the path "<path>" is checked
    Then the path is rejected

    Examples:
      | path                   |
      | ../etc/passwd          |
      | docs/../../secret      |
      | /etc/passwd            |
      | docs\file.txt          |
      | bad<NUL>name.txt       |
      | docs/./file.txt        |
      | .hidden                |
      | docs/.env              |
      | __pycache__/mod.pyc    |

  Scenario: Hide excluded files and folders
    Given hidden and visible files and folders
    When the root is listed and its folder tree is requested
    Then only the visible entries are listed
    And only the visible folder appears in the tree

  Scenario: Search and sort entries
    Given folders and files of different sizes and types
    When the root is sorted by descending size
    Then the entries are "b_dir, a_dir, alpha.txt, beta.txt"
    When the root is searched for "alp"
    Then the entries are "alpha.txt"
    When image and archive files are added
    And the root is sorted by descending actions
    Then the files are "beta.txt, alpha.txt, photo.png, archive.zip"
    When the root is sorted by ascending actions
    Then the files are "archive.zip, photo.png, alpha.txt, beta.txt"

  Scenario: Create, rename and delete entries
    When a folder "projects" is created
    Then the created entry is a folder
    When a file "projects/notes.txt" is created with content "initial content"
    Then the created path is "projects/notes.txt"
    When "projects/notes.txt" is renamed to "todo.txt"
    Then the created path is "projects/todo.txt"
    And "projects/todo.txt" contains "initial content"
    When a folder "projects" is created
    Then the operation is rejected because the entry exists
    When "projects" is deleted
    Then "projects" does not exist

  Scenario: Choose how to handle an existing upload
    When "report.txt" is uploaded with content "v1" using "rename"
    Then the upload is "uploaded" as "report.txt"
    When "report.txt" is uploaded with content "v2-renamed" using "rename"
    Then the upload is "renamed" as "report (1).txt"
    When "report.txt" is uploaded with content "v3-overwritten" using "overwrite"
    Then the upload is "overwritten" as "report.txt"
    And "report.txt" contains "v3-overwritten"
    When "report.txt" is uploaded with content "v4-skipped" using "skip"
    Then the upload is "skipped" as "report.txt"
    And "report.txt" contains "v3-overwritten"

  Scenario: Enforce upload size and extension limits
    Given uploads are limited to 5 bytes and the ".txt" extension
    When "run.sh" is uploaded with content "hi" using "rename"
    Then the upload is rejected as unsupported
    When "big.txt" is uploaded with content "123456" using "rename"
    Then the upload is rejected as too large

  Scenario Outline: Do not overwrite a concurrent upload
    Given a concurrent file appears during a "<strategy>" upload
    When "<strategy>.txt" is uploaded with content "uploaded" using "<strategy>"
    Then "<strategy>.txt" contains "concurrent"
    And the concurrent upload is "<status>"

    Examples:
      | strategy | status  |
      | rename   | renamed |
      | skip     | skipped |

  Scenario: Read and edit text while rejecting binary content
    Given a file "app.py" with content "print('v1')"
    When "app.py" is read in the editor
    Then the editor content is "print('v1')"
    When "app.py" is saved with content "print('v2')"
    Then "app.py" contains "print('v2')"
    Given binary data named "fake.txt"
    When "fake.txt" is read in the editor
    Then the editor operation is rejected
    Given binary data named "image.png"
    When "image.png" is read in the editor
    Then the editor operation is rejected

  Scenario: Read a non-editable text file without allowing changes
    Given a file "source.c" with content "int main() {}"
    When "source.c" is read in the editor
    Then the editor content is "int main() {}"
    When "source.c" is saved with content "replacement"
    Then the editor operation is rejected
    And "source.c" contains "int main() {}"

  Scenario Outline: Only safe formats may be displayed inline
    Given a file "<name>" with content "content"
    When "<name>" is prepared for download
    Then inline display is "<allowed>"

    Examples:
      | name      | allowed |
      | pic.png   | yes     |
      | xss.svg   | no      |
      | page.html | no      |

  Scenario: Download folders as ZIP within configured limits
    Given a folder "bundle" containing "one.txt" and "two.txt"
    When "bundle" is prepared as a ZIP download
    Then the ZIP is named "bundle.zip" and contains both files
    When the ZIP limit is reduced to one entry
    Then preparing "bundle" as a ZIP is rejected as too large

  Scenario: Include empty folders in ZIP downloads
    Given an empty folder "bundle/empty"
    When "bundle" is prepared as a ZIP download
    Then the ZIP contains the empty folder "bundle/empty/"

  Scenario: Prevent modifications in read-only mode
    Given the file manager is read-only
    When a folder "blocked" is created
    Then the operation is denied
    When "anything" is deleted
    Then the operation is denied

  Scenario: Use a non-filesystem storage backend safely
    Given an in-memory storage containing "folder/hello.txt"
    When the in-memory folder is listed and read
    Then it contains "hello.txt" with content "from memory"
    When the in-memory file is edited
    Then the editor operation is rejected
    And the in-memory file still contains "from memory"
    When the in-memory file is copied and deleted
    Then the copied in-memory file no longer exists

  Scenario: Reject overwriting in non-filesystem storage
    Given an in-memory source and destination with the same file name
    When an in-memory file is copied with overwrite
    Then the operation is rejected as unsupported
    When an in-memory file is uploaded with overwrite
    Then the operation is rejected as unsupported
    And the in-memory destination still contains "original"
