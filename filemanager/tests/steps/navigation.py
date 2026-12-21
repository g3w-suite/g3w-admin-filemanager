from behave import given, then, when
from playwright.sync_api import expect


@given("the file manager is open")
def file_manager_open(context):
    expect(context.page.locator("[data-fb-entries]")).to_contain_text("a.txt")


@given('the file manager is open in "{path}"')
def file_manager_open_in(context, path):
    file_manager_open(context)
    context.page.evaluate("path => manager.loadDirectory(path)", path)


@when('I search for "{query}" and refresh the current directory')
def search_and_refresh(context, query):
    context.page.get_by_label("Search").fill(query)
    context.page.wait_for_function(
        "q => testState.requests.some(r => r.path === '/list' && r.query === q)", arg=query
    )
    context.page.get_by_role("button", name="Refresh", exact=True).click()
    context.page.wait_for_function(
        "q => testState.requests.filter(r => r.path === '/list' && r.query === q).length === 2",
        arg=query,
    )


@then('the refresh request includes the search "{query}"')
def refresh_includes_search(context, query):
    params = context.page.evaluate("testState.listParams.at(-1)")
    assert params["path"] == ""
    assert params["q"] == query


@when('I schedule another search and open "{path}"')
def search_then_navigate(context, path):
    context.page.evaluate("""() => {
      const clear = window.clearTimeout;
      window.clearTimeout = id => {
        if (id === window.pendingSearchTimer) window.searchCancelled = true;
        clear(id);
      };
    }""")
    context.page.get_by_label("Search").fill("pending")
    context.page.evaluate("window.pendingSearchTimer = manager.searchTimer")
    context.page.locator("[data-tree-path]").filter(has_text=path).click()
    context.page.wait_for_function("path => manager.state.currentPath === path", arg=path)


@then("the directory request has an empty search")
def directory_search_empty(context):
    params = context.page.evaluate("testState.listParams.at(-1)")
    assert params["path"] == "spatialite"
    assert params["q"] == ""


@then("the search field is empty and the pending search was cancelled")
def search_cleared(context):
    expect(context.page.get_by_label("Search")).to_have_value("")
    assert context.page.evaluate("window.searchCancelled") is True


@when('I request "{first}" and then "{second}"')
def request_directories(context, first, second):
    context.page.evaluate("""([first, second]) => {
      testState.holdPaths = [first, second];
      testState.firstRequest = manager.loadDirectory(first);
      testState.secondRequest = manager.loadDirectory(second);
    }""", [first, second])
    context.page.wait_for_function(
        "paths => paths.every(path => testState.held[path])", arg=[first, second]
    )


@when('the response for "{second}" arrives before the response for "{first}"')
def resolve_out_of_order(context, second, first):
    context.page.evaluate("""async ([second, first]) => {
      finishDirectory(second);
      await testState.secondRequest;
      finishDirectory(first);
      await testState.firstRequest;
    }""", [second, first])


@then('the current directory remains "{path}"')
def current_directory(context, path):
    assert context.page.evaluate("manager.state.currentPath") == path


@when('I start uploading "{first}" and "{second}"')
def start_uploads(context, first, second):
    context.page.evaluate("""() => {
      manager._uploadSingleFileXhr = (file, mode, path) => {
        testState.uploads.push({name: file.name, path});
        if (testState.uploads.length === 1) {
          return new Promise(resolve => { testState.finishUpload = resolve; });
        }
        return Promise.resolve({status: 'uploaded'});
      };
    }""")
    context.page.get_by_role("button", name="Upload", exact=True).click()
    context.page.locator('[data-fb-modal-body] input[type="file"]').set_input_files([
        {"name": first, "mimeType": "text/plain", "buffer": b"a"},
        {"name": second, "mimeType": "text/plain", "buffer": b"b"},
    ])
    context.page.get_by_role("button", name="uploadStart").click()
    context.page.wait_for_function("testState.uploads.length === 1")


@when('I change the current directory to "{path}" before the first upload finishes')
def change_directory_during_upload(context, path):
    context.page.evaluate("path => manager.loadDirectory(path)", path)
    context.page.evaluate("testState.finishUpload({status: 'uploaded'})")


@then('both files are uploaded to "{path}"')
def upload_destinations(context, path):
    context.page.wait_for_function(
        "document.querySelectorAll('.fb-upload-badge.is-done').length === 2"
    )
    assert context.page.evaluate("testState.uploads") == [
        {"name": "a.txt", "path": path}, {"name": "b.txt", "path": path},
    ]


@when('I choose to copy "{name}"')
def choose_copy(context, name):
    context.page.locator("[data-fb-entries] .fb-entry").filter(has_text=name).click()
    context.page.get_by_role("button", name="Copy", exact=True).click()
    expect(context.page.locator("[data-fb-modal]")).to_be_visible()


@when('I select the destination "{path}"')
def select_destination(context, path):
    context.destination = context.page.locator(".fb-folder-picker").get_by_role(
        "button", name=path, exact=True
    )
    context.destination.click()


@then("the destination is a pressed button")
def destination_pressed(context):
    assert context.destination.evaluate("node => node.tagName") == "BUTTON"
    expect(context.destination).to_have_attribute("aria-pressed", "true")


@when("the transfer API reports a completed operation with a cleanup error")
def completed_operation_error(context):
    context.error = context.page.evaluate("""async () => {
      try {
        await manager._apiPostJson('/transfer', {});
        return null;
      } catch (error) {
        return {message: error.message, completed: error.operationCompleted};
      }
    }""")


@then("the error retains its message and completed status")
def error_details(context):
    assert context.error == {"message": "cleanup failed", "completed": True}


def remember_requests(context):
    context.request_count = context.page.evaluate("testState.requests.length")


@when("I confirm the copy and cleanup fails after completion")
def confirm_copy(context):
    remember_requests(context)
    context.page.get_by_role("button", name="copyHere", exact=True).click()


@then("the transfer dialog closes and the file list and tree are refreshed")
def transfer_refreshed(context):
    expect(context.page.locator("[data-fb-modal]")).to_be_hidden()
    refreshed_without_notification(context)
    request = context.page.evaluate(
        "start => testState.requests.slice(start).find(r => r.path === '/transfer')",
        context.request_count,
    )
    assert request["body"]["destination"] == "spatialite"
    assert request["body"]["sources"] == ["a.txt"]
    assert request["body"]["mode"] == "copy"


@when('I drag "{source}" to "{destination}" and cleanup fails after completion')
def drag_move(context, source, destination):
    remember_requests(context)
    context.page.evaluate("""([source, destination]) => {
      const dataTransfer = new DataTransfer();
      dataTransfer.setData('application/x-g3w-filemanager',
        JSON.stringify([{path: source, is_dir: false}]));
      document.querySelector(`[data-tree-path="${destination}"]`).dispatchEvent(
        new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer})
      );
    }""", [source, destination])


@then("the file list and tree are refreshed without a success notification")
def refreshed_without_notification(context):
    context.page.wait_for_function("""start => {
      const paths = testState.requests.slice(start).map(request => request.path);
      return paths.includes('/list') && paths.includes('/tree');
    }""", arg=context.request_count)
    expect(context.page.locator("[data-fb-toasts]")).to_contain_text("cleanup failed")
    expect(context.page.locator("[data-fb-toasts] .is-success")).to_have_count(0)
