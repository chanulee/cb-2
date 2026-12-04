#pragma once

#include <string>
#include <vector>

struct cJSON;

// Finding Garden on the LAN and asking it who it is. Protocol: PROTOCOL.md.
namespace bloom::garden {

// A session as Garden describes it (PROTOCOL.md, "Sessions").
struct Session {
    std::string id;
    std::string stage;          // "speak", "choose" or "done": what the Pond does next
    std::string kind;           // opening, socratic, counter, compare, closing, done
    std::string prompt;         // the line to show before the person speaks
    int progress = 0;           // the ring, 0..100
    std::vector<std::string> keywords;
    bool open() const { return !id.empty(); }
};

struct Hello {
    bool ok = false;            // Garden answered
    bool ready = false;         // its speech and language models are loaded
    int wpm = 270;
    std::string opening;
    int breath_ms = 8000;       // shortest breathing pause between speech and the next prompt
    Session session;            // the session open on this Pond, if any
    bool has_firmware = false;  // Garden holds a Pond image
    bool firmware_auto = false; // install without asking
    std::string firmware_version;
    std::string firmware_sha256;
    std::string firmware_url;   // absolute
};

/**
 * "http://host:port" of Garden, or "" when it cannot be found. Uses the address typed
 * in Settings if there is one, otherwise an mDNS query for _bloom._tcp (blocks up to 3 s).
 */
std::string base_url();
/** True when the address came from Settings rather than from discovery. */
bool manual();
/** Forget the discovered address so the next base_url() searches again. */
void forget();
Hello hello();
/** Read a session object; an absent or null one gives a Session that is not open. */
Session parse_session(const cJSON *object);
/** POST a JSON body to Garden and return the answer's body, or "" when it failed. */
std::string post(const std::string &path, const std::string &json);

}  // namespace bloom::garden
