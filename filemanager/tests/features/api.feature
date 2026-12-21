@backend
Feature: File manager views and API
  Background:
    Given an isolated Django file manager

  Scenario Outline: Standalone permissions for the home page and list API
    Given the API client is "<role>"
    When the client requests the "<endpoint>" endpoint using GET
    Then the API response status is <status>
    Examples:
      | role      | endpoint | status |
      | anonymous | home     | 302    |
      | anonymous | list     | 401    |
      | regular   | home     | 403    |
      | regular   | list     | 403    |
      | staff     | home     | 200    |

  Scenario: The existing home route exposes the new API and editor assets
    Given the API client is "staff"
    When the client opens the existing file manager home
    Then the home route resolves correctly and contains the file manager and list API
    And the home page includes the CodeMirror Python assets
    When the client requests the "list" endpoint using GET
    Then the API response status is 200

  Scenario: A language-prefixed home still renders the application
    Given the API client is "staff"
    And the home is configured with an English language prefix
    When the client opens the existing file manager home
    Then the home URL is "/en/filemanager/" and renders the file manager

  Scenario: A custom standalone permission grants access to a regular user
    Given the API client is "regular"
    And the API accepts all authenticated users
    When the client requests the "list" endpoint using GET
    Then the API response status is 200

  Scenario: The legacy readfolder route retains authentication and listing compatibility
    Given the legacy route is "/filemanager/api/files/"
    When the client reads legacy folder "/"
    Then the API response status is 401
    Given the API client is "regular"
    When the client reads legacy folder "/"
    Then the API response status is 403
    Given the API client is "staff"
    And API storage has a file "example.txt" containing "example"
    When the client reads legacy folder "/"
    Then the legacy entries are "/example.txt"
    Given API storage has a folder "folder"
    And API storage has a file "folder/example.txt" containing "example"
    When the client reads legacy folder "/"
    Then the legacy entries are "/folder/, /example.txt"
    When the client reads legacy folder "/folder/"
    Then the legacy entries are "/folder/example.txt"
    When the client calls the legacy route with mode "delete" and path "/"
    Then the API response status is 400
    When the client reads legacy folder "/../"
    Then the API response status is 400

  Scenario Outline: G3W rejects unauthenticated and staff-only users on every endpoint
    Given G3W editor roles are configured
    And the API client is "<role>"
    When the client requests the "<endpoint>" endpoint using <method>
    Then the API response status is <status>
    Examples:
      | role      | endpoint | method | status |
      | anonymous | home     | GET    | 302    |
      | anonymous | list     | GET    | 401    |
      | anonymous | tree     | GET    | 401    |
      | anonymous | mkdir    | POST   | 401    |
      | anonymous | upload   | POST   | 401    |
      | anonymous | rename   | POST   | 401    |
      | anonymous | transfer | POST   | 401    |
      | anonymous | delete   | POST   | 401    |
      | anonymous | content  | GET    | 401    |
      | anonymous | content  | POST   | 401    |
      | anonymous | download | GET    | 401    |
      | anonymous | zip      | POST   | 401    |
      | staff     | home     | GET    | 403    |
      | staff     | list     | GET    | 403    |
      | staff     | tree     | GET    | 403    |
      | staff     | mkdir    | POST   | 403    |
      | staff     | upload   | POST   | 403    |
      | staff     | rename   | POST   | 403    |
      | staff     | transfer | POST   | 403    |
      | staff     | delete   | POST   | 403    |
      | staff     | content  | GET    | 403    |
      | staff     | content  | POST   | 403    |
      | staff     | download | GET    | 403    |
      | staff     | zip      | POST   | 403    |

  Scenario Outline: Both G3W editor roles have isolated directories
    Given G3W editor roles are configured
    And API storage has a file "shared.txt" containing "admin"
    And the API client is "<editor>"
    When the client requests the "home" endpoint using GET
    Then the API response status is 200
    When the client creates API file "own.txt" containing "<editor>"
    Then the API response status is 201
    And API storage file "<editor>/own.txt" contains "<editor>"
    When the client requests the "list" endpoint using GET
    Then the API listing names are "own.txt"
    When the client reads legacy folder "/"
    Then the legacy entries are "/own.txt"
    When the client reads API file "../shared.txt"
    Then the API response is not successful
    Examples:
      | editor  |
      | editor1 |
      | editor2 |

  Scenario: G3W administrator sees the shared root unless also an editor
    Given G3W editor roles are configured
    And API storage has a file "shared.txt" containing "admin"
    And API storage has a folder "editor1"
    And API storage has a folder "editor2"
    And the API client is "admin"
    When the client requests the "list" endpoint using GET
    Then the API listing names are "editor1, editor2, shared.txt"
    Given the administrator is also a level 1 editor
    When the client requests the "list" endpoint using GET
    Then the API listing is empty

  Scenario: A custom permission cannot bypass G3W roles
    Given G3W editor roles are configured
    And the API accepts all authenticated users
    And the API client is "staff"
    When the client requests the "list" endpoint using GET
    Then the API response status is 403

  Scenario: Editor isolation also applies to the DATASOURCE_PATH fallback
    Given G3W editor roles are configured
    And API storage has a folder "editor1"
    And API storage has a file "editor1/own.txt" containing "editor1"
    And API storage has a folder "editor2"
    And API storage has a file "editor2/own.txt" containing "editor2"
    And the API client is "editor1"
    And the API uses DATASOURCE_PATH as its root
    When the client reads API file "own.txt"
    Then the API file content is "editor1"
    When the client reads API file "../editor2/own.txt"
    Then the API response is not successful

  Scenario: Editor isolation rejects a configured storage backend
    Given G3W editor roles are configured
    And the API client is "editor1"
    And the API uses a configured filesystem storage backend
    When the client requests the editor listing with incompatible storage
    Then the API rejects the incompatible storage configuration

  Scenario: Editor isolation rejects a symlink to another editor
    Given G3W editor roles are configured
    And API storage has a folder "editor2"
    And editor1's root is a symlink to editor2's root
    And the API client is "editor1"
    When the client requests the "list" endpoint using GET
    Then the API response status is 403

  Scenario: Mutations require a CSRF token
    Given the API client is "staff" with CSRF enforcement
    When the client creates API folder "nocsrf" in ""
    Then the API response status is 403

  Scenario: A failed batch transfer reports rollback
    Given the API client is "staff"
    And API storage has batch transfer files
    And the API transfer copy fails with a disk error
    When the client moves the batch to "destination"
    Then the API response status is 500
    And the API transfer reports that changes were rolled back
    And API storage file "source/a.txt" exists
    And API storage file "source/b.txt" exists

  Scenario: A failed cleanup reports that the transfer completed
    Given the API client is "staff"
    And API storage has batch transfer files
    And the API transfer cleanup fails
    When the client moves the batch to "destination"
    Then the API response status is 500
    And the API transfer reports completion despite cleanup failure
    And API storage file "destination/a.txt" exists
    And API storage file "destination/b.txt" exists

  Scenario: Manage files, download safely, and delete through the API
    Given the API client is "staff"
    When the client creates API folder "docs" in ""
    Then the API response status is 201
    When the client uploads "readme.txt" to "docs" with content "first version" and conflict "rename"
    Then the API response status is 201
    When the client uploads "readme.txt" to "docs" with content "reloaded version" and conflict "overwrite"
    Then the API response status is 201
    And the API upload reports "overwritten"
    When the client reads API file "docs/readme.txt"
    Then the API response status is 200
    And the API file content is "reloaded version"
    When the client saves API file "docs/readme.txt" with content "edited in browser"
    Then the API response status is 200
    And API storage file "docs/readme.txt" contains "edited in browser"
    When the client creates API file "extra.json" in "docs" containing '{"ok": true}'
    Then the API response status is 201
    When the client renames API file "docs/extra.json" to "meta.json"
    Then the API response status is 200
    When the client copies API file "docs/meta.json" to ""
    Then the API response status is 200
    And API storage file "meta.json" exists
    Given API storage has a folder "target"
    When the client moves API file "meta.json" to "target"
    Then the API response status is 200
    And API storage path "meta.json" does not exist
    And API storage file "target/meta.json" exists
    Given API storage has a ZIP "archive.zip" containing "unpacked.txt" with content "extracted"
    When the client extracts API archive "archive.zip"
    Then the API response status is 200
    And API storage file "unpacked.txt" contains "extracted"
    When the client lists API folder "docs"
    Then the API response status is 200
    And the API response is not cacheable
    And the API listing names are "meta.json, readme.txt"
    When the client requests the "tree" endpoint using GET
    Then the API response status is 200
    And the first API tree node is "docs"
    Given API storage has a PNG image "img.png"
    When the client downloads API file "img.png" inline
    Then the API response status is 200
    And the API download is "inline" and prevents MIME sniffing
    Given API storage has a file "bad.html" containing "<script>alert(1)</script>"
    When the client downloads API file "bad.html" inline
    Then the API response status is 200
    And the API download is "attachment"
    When the client downloads API folder "docs" as a ZIP
    Then the API response status is 200
    And the API ZIP contains "docs/meta.json, docs/readme.txt"
    When the client deletes API paths "docs, target, archive.zip, unpacked.txt"
    Then the API response status is 200
    And API storage path "docs" does not exist
    And API storage path "target" does not exist
    And API storage path "archive.zip" does not exist
    And API storage path "unpacked.txt" does not exist

  Scenario: Embed the file manager with a custom root label
    Given the API client is "staff"
    When the file manager template tag is rendered with label "Custom"
    Then the embedded file manager displays "Custom"

  Scenario Outline: The UI and API error use the requested language
    Given the API client is "staff"
    And the API language is "<language>"
    When the client opens the existing file manager home
    Then the API home contains "<new_folder>" and "<refresh>"
    When the client requests an invalid API transfer
    Then the API error is "<error>"
    Examples:
      | language | new_folder    | refresh       | error                                                  |
      | en       | New folder    | Refresh       | Transfer mode must be 'move' or 'copy'.                |
      | it       | Nuova cartella | Ricarica vista | La modalità di trasferimento deve essere 'move' o 'copy'. |
