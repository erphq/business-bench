export default {
  fetch(request, env) {
    const url = new URL(request.url);
    const publicHost = url.hostname === "businessbench.org" || url.hostname === "www.businessbench.org";

    // Resolve old case bookmarks and host aliases in one hop, retaining filters.
    const legacyCases = ["/tasks/10000", "/tasks/10000/", "/tasks/10000.html"].includes(url.pathname);
    if (publicHost && (legacyCases || url.protocol !== "https:" || url.hostname !== "businessbench.org")) {
      if (legacyCases) url.pathname = "/cases";
      url.protocol = "https:";
      url.hostname = "businessbench.org";
      url.port = "";
      return Response.redirect(url.href, 308);
    }

    // Preserve asset headers, sitemap redirects, and real 404 responses.
    return env.ASSETS.fetch(request);
  },
};
