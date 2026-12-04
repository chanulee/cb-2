// Bloom 2 Pond: press, speak, and read Garden's answer one word at a time.
#include "bsp/esp-bsp.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "garden.hpp"
#include "mic.h"
#include "network.hpp"
#include "ota.hpp"
#include "push.hpp"
#include "settings.hpp"
#include "ui.hpp"

namespace {

constexpr char TAG[] = "pond";
constexpr gpio_num_t BOOT_BUTTON = GPIO_NUM_0;
constexpr int64_t CONFIRM_AFTER_US = 60LL * 1000 * 1000;

// Keeps the home screen honest about Wi-Fi and Garden. Installs new firmware when Garden
// pushes ("Update Ponds now" in the dashboard), which wakes this task at once.
void link_task(void *)
{
    using bloom::ui::Link;
    bool confirmed = false;
    bool update_requested = false;
    bloom::push::start(xTaskGetCurrentTaskHandle());
    while (true) {
        Link link = Link::no_wifi;
        bloom::garden::Hello hello;
        if (bloom::network::has_credentials()) {
            link = Link::connecting;
            if (bloom::network::connected()) {
                hello = bloom::garden::hello();
                if (!hello.ok) bloom::garden::forget();     // search again next time
                link = !hello.ok ? Link::searching : hello.ready ? Link::ready : Link::loading;
            }
        }
        // A freshly updated image counts as working once it has joined Wi-Fi (or has
        // simply run for a minute, so an offline router does not cause a rollback).
        if (!confirmed && (bloom::network::connected() || esp_timer_get_time() > CONFIRM_AFTER_US)) {
            bloom::ota::confirm_running_image();
            confirmed = true;
        }
        {
            bloom::ui::Lock lock;
            bloom::ui::set_link(link, hello);
            const bool wanted = update_requested ? bloom::ota::available(hello)
                                                 : bloom::ota::should_auto_install(hello);
            if (hello.ok && !bloom::ota::available(hello)) update_requested = false;   // already current
            if (wanted && bloom::ui::idle()) {
                update_requested = false;
                bloom::ui::start_update(hello);
            }
        }
        // A pushed update that found the Pond mid-turn is retried every 3 s until it is idle.
        // Every 2 s once ready: a session started on the Garden's tree should reach the
        // Pond while the person is still walking over to pick it up.
        const uint32_t wait_ms = (link == Link::ready && !update_requested) ? 2000 : 3000;
        if (ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(wait_ms)) > 0) update_requested = true;
    }
}

// The BOOT button on the side does the same as the on-screen talk button.
void button_task(void *)
{
    gpio_config_t config = {};
    config.pin_bit_mask = 1ULL << BOOT_BUTTON;
    config.mode = GPIO_MODE_INPUT;
    config.pull_up_en = GPIO_PULLUP_ENABLE;
    gpio_config(&config);
    // A short press talks; holding for 0.8 s ends the session (the "long press").
    constexpr int LONG_PRESS_TICKS = 800 / 30;
    int held = 0;
    while (true) {
        const bool down = gpio_get_level(BOOT_BUTTON) == 0;
        if (down) {
            if (++held == LONG_PRESS_TICKS) {
                bloom::ui::Lock lock;
                bloom::ui::end_session();
            }
        } else {
            if (held > 0 && held < LONG_PRESS_TICKS) {
                bloom::ui::Lock lock;
                bloom::ui::toggle_talk();
            }
            held = 0;
        }
        vTaskDelay(pdMS_TO_TICKS(30));
    }
}

}  // namespace

extern "C" void app_main(void)
{
    ESP_ERROR_CHECK(bloom::settings::init());
    ESP_ERROR_CHECK(bloom::network::init());

    lv_display_t *display = bsp_display_start();
    if (display == nullptr) {
        ESP_LOGE(TAG, "display did not start");
        return;
    }
    bsp_display_brightness_set(bloom::settings::get_int("brightness", 80));
    if (mic_init() != ESP_OK) ESP_LOGE(TAG, "microphone did not start");

    {
        bloom::ui::Lock lock;
        bloom::ui::build();
    }
    ESP_LOGI(TAG, "%s firmware %s", bloom::network::device_id().c_str(), bloom::ota::running_version().c_str());
    xTaskCreate(link_task, "bloom_link", 6144, nullptr, 3, nullptr);
    xTaskCreate(button_task, "bloom_button", 3072, nullptr, 3, nullptr);
}
