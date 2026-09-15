/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body (X-Y coordinated + independent Z axis)
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "usb_device.h"
#include "usbd_cdc_if.h"
#include "motion_executor.h"    /* X-Y gantry */
#include "motion_executor_z.h"  /* Independent Z axis */

#include <string.h>
#include <stdio.h>
#include <stdlib.h>

/* Fallbacks if not already declared */
#ifndef RX_BUFFER_SIZE
#define RX_BUFFER_SIZE 64
#endif
#ifndef CDC_HELPERS_DECLARED
int  CDC_Transmit_Enqueue(uint8_t* Buf, uint16_t Len);
void CDC_ProcessTxQueue(void);
#endif

void SystemClock_Config(void);
static void MX_GPIO_Init(void);

/* Blink state */
volatile uint32_t blink_duration_ms = 0;
volatile uint32_t blink_delay_ms    = 0;
uint32_t blink_start_time           = 0;

uint8_t g_usb_rx_buffer[RX_BUFFER_SIZE];
volatile uint8_t g_new_usb_data = 0;

int main(void)
{
  HAL_Init();
  SystemClock_Config();
  MX_GPIO_Init();
  MX_USB_DEVICE_Init();

  /* Initialize motion subsystems */
  Motion_InitXY();
  Motion_InitZ();

  while (1)
  {
    CDC_ProcessTxQueue();

    if (g_new_usb_data == 1)
    {
      char *command = (char*)g_usb_rx_buffer;
      command[strcspn(command, "\r\n")] = '\0';

      int valid = 0;

      if (strncmp(command, "MOVE", 4) == 0) {
        /* Parse X/Y/Z/S tokens */
        int have_x = 0, have_y = 0, have_z = 0;
        int32_t x_mm = 0, y_mm = 0, z_mm = 0;
        uint32_t feed_mm_min = 300;

        char *xptr = strstr(command, "X");
        if (xptr) { x_mm = (int32_t)strtol(xptr + 1, NULL, 10); have_x = 1; }

        char *yptr = strstr(command, "Y");
        if (yptr) { y_mm = (int32_t)strtol(yptr + 1, NULL, 10); have_y = 1; }

        char *zptr = strstr(command, "Z");
        if (zptr) { z_mm = (int32_t)strtol(zptr + 1, NULL, 10); have_z = 1; }

        char *sptr = strstr(command, "S");
        if (sptr) {
          long s = strtol(sptr + 1, NULL, 10);
          if (s > 0) feed_mm_min = (uint32_t)s;
        }

        /* At least one axis required */
        if (!have_x && !have_y && !have_z) {
          valid = 0;
          goto send_reply;
        }

        /* Busy check (any motion blocks new) */
        if (Motion_XY_IsBusy() || Motion_Z_IsBusy()) {
          uint8_t msg[] = "BUSY\r\n";
            CDC_Transmit_Enqueue(msg, sizeof(msg) - 1);
          valid = 0;
          goto send_reply;
        }

        /* Z-only move */
        if (have_z && !have_x && !have_y) {
          valid = Move_Z(z_mm, feed_mm_min) ? 1 : 0;
        }
        else {
          /* X/Y move (ignore Z if present together for now) */
          if (!have_x) x_mm = 0;
          if (!have_y) y_mm = 0;
          valid = Move_Gantry_XY(x_mm, y_mm, feed_mm_min) ? 1 : 0;
        }
      }
      else if (strcmp(command, "A") == 0) {
        blink_duration_ms = 5000;  blink_delay_ms = 100;  valid = 1;
      } else if (strcmp(command, "B") == 0) {
        blink_duration_ms = 10000; blink_delay_ms = 500;  valid = 1;
      } else if (strcmp(command, "C") == 0) {
        blink_duration_ms = 20000; blink_delay_ms = 1000; valid = 1;
      }

send_reply:
      {
        uint8_t ack[96];
        int n = snprintf((char*)ack, sizeof(ack),
                         valid ? "ACK %s OK\r\n" : "ERR %s\r\n", command);
        if (n < 0) n = 0;
        if (n > (int)sizeof(ack)) n = sizeof(ack);
        CDC_Transmit_Enqueue(ack, (uint16_t)n);
      }

      if (valid && blink_duration_ms > 0) {
        blink_start_time = HAL_GetTick();
      }

      g_new_usb_data = 0;
    }

    /* Blink executor */
    if (blink_duration_ms > 0)
    {
      uint32_t now = HAL_GetTick();
      if ((now - blink_start_time) >= blink_duration_ms) {
        blink_duration_ms = 0;
        HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, GPIO_PIN_RESET);
      } else {
        static uint32_t last_toggle = 0;
        if (blink_delay_ms > 0 && (now - last_toggle) >= blink_delay_ms) {
          HAL_GPIO_TogglePin(GPIOB, GPIO_PIN_6);
          last_toggle = now;
        }
      }
    }

    HAL_Delay(1);
  }
}

void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};
  RCC_PeriphCLKInitTypeDef PeriphClkInit = {0};

  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState       = RCC_HSE_ON;
  RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
  RCC_OscInitStruct.HSIState       = RCC_HSI_ON;
  RCC_OscInitStruct.PLL.PLLState   = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource  = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLMUL     = RCC_PLL_MUL6;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) { Error_Handler(); }

  RCC_ClkInitStruct.ClockType      = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK |
                                     RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource   = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider  = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_1) != HAL_OK) { Error_Handler(); }

  PeriphClkInit.PeriphClockSelection = RCC_PERIPHCLK_USB;
  PeriphClkInit.UsbClockSelection    = RCC_USBCLKSOURCE_PLL;
  if (HAL_RCCEx_PeriphCLKConfig(&PeriphClkInit) != HAL_OK) { Error_Handler(); }
}

static void MX_GPIO_Init(void)
{
  __HAL_RCC_GPIOD_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  GPIO_InitTypeDef GPIO_InitStruct = {0};
  GPIO_InitStruct.Pin   = GPIO_PIN_6;
  GPIO_InitStruct.Mode  = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull  = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, GPIO_PIN_RESET);
}

void Error_Handler(void)
{
  __disable_irq();
  while (1) { }
}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
  (void)file; (void)line;
}
#endif
