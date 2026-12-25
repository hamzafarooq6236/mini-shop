// The pytest HTML report draws itself with inline scripts, which Jenkins blocks by default.
// `sandbox` without `allow-same-origin` still keeps those scripts away from the Jenkins session.
System.setProperty("hudson.model.DirectoryBrowserSupport.CSP",
    "sandbox allow-scripts; default-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
