@browser
Feature: File manager navigation and transfers
  Directory changes, uploads and completed transfers keep the browser consistent.

  Scenario: Keep a search on refresh but clear it when navigating
    Given the file manager is open
    When I search for "spatial" and refresh the current directory
    Then the refresh request includes the search "spatial"
    When I schedule another search and open "spatialite"
    Then the directory request has an empty search
    And the search field is empty and the pending search was cancelled

  Scenario: Ignore a directory response that arrives after a newer response
    Given the file manager is open
    When I request "first" and then "second"
    And the response for "second" arrives before the response for "first"
    Then the current directory remains "second"

  Scenario: Keep the upload destination fixed while the directory changes
    Given the file manager is open in "original"
    When I start uploading "a.txt" and "b.txt"
    And I change the current directory to "other" before the first upload finishes
    Then both files are uploaded to "original"

  Scenario: Select a transfer destination with an accessible button
    Given the file manager is open
    When I choose to copy "a.txt"
    And I select the destination "spatialite"
    Then the destination is a pressed button

  Scenario: Report a completed operation even if cleanup failed
    Given the file manager is open
    When the transfer API reports a completed operation with a cleanup error
    Then the error retains its message and completed status

  Scenario: Refresh and close the transfer dialog after a completed operation with a cleanup error
    Given the file manager is open
    When I choose to copy "a.txt"
    And I select the destination "spatialite"
    And I confirm the copy and cleanup fails after completion
    Then the transfer dialog closes and the file list and tree are refreshed

  Scenario: Refresh after a drag move completes but cleanup fails
    Given the file manager is open
    When I drag "source/a.txt" to "destination" and cleanup fails after completion
    Then the file list and tree are refreshed without a success notification
