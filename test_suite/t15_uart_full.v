module uart_transceiver(
    input clk,
    input rst_n,
    input tx_start,
    input [7:0] tx_data,
    input rx_in,
    input [15:0] baud_div,
    input parity_en,
    input parity_odd,
    output reg tx_out,
    output reg tx_busy,
    output reg tx_done,
    output reg [7:0] rx_data,
    output reg rx_valid,
    output reg rx_error,
    output reg rx_busy
);
    localparam TX_IDLE   = 3'b000;
    localparam TX_START  = 3'b001;
    localparam TX_DATA   = 3'b010;
    localparam TX_PARITY = 3'b011;
    localparam TX_STOP   = 3'b100;

    localparam RX_IDLE   = 3'b000;
    localparam RX_START  = 3'b001;
    localparam RX_DATA   = 3'b010;
    localparam RX_PARITY = 3'b011;
    localparam RX_STOP   = 3'b100;
    localparam RX_ERROR  = 3'b101;

    reg [2:0] tx_state, tx_next;
    reg [2:0] rx_state, rx_next;

    reg [15:0] tx_baud_cnt;
    reg [15:0] rx_baud_cnt;
    reg tx_baud_tick, rx_baud_tick;

    reg [2:0] tx_bit_idx;
    reg [7:0] tx_shift;
    reg tx_parity_bit;

    reg [2:0] rx_bit_idx;
    reg [7:0] rx_shift;
    reg rx_parity_calc;
    reg rx_parity_rcvd;
    reg [1:0] rx_sync;
    reg rx_filtered;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_sync <= 2'b11;
            rx_filtered <= 1'b1;
        end else begin
            rx_sync <= {rx_sync[0], rx_in};
            rx_filtered <= rx_sync[1];
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_baud_cnt <= 0;
            tx_baud_tick <= 0;
        end else if (tx_state == TX_IDLE) begin
            tx_baud_cnt <= 0;
            tx_baud_tick <= 0;
        end else begin
            if (tx_baud_cnt >= baud_div - 1) begin
                tx_baud_cnt <= 0;
                tx_baud_tick <= 1;
            end else begin
                tx_baud_cnt <= tx_baud_cnt + 1;
                tx_baud_tick <= 0;
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_baud_cnt <= 0;
            rx_baud_tick <= 0;
        end else if (rx_state == RX_IDLE) begin
            rx_baud_cnt <= 0;
            rx_baud_tick <= 0;
        end else begin
            if (rx_baud_cnt >= baud_div - 1) begin
                rx_baud_cnt <= 0;
                rx_baud_tick <= 1;
            end else begin
                rx_baud_cnt <= rx_baud_cnt + 1;
                rx_baud_tick <= 0;
            end
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_state <= TX_IDLE;
            tx_out <= 1; tx_busy <= 0; tx_done <= 0;
            tx_bit_idx <= 0; tx_shift <= 0;
            tx_parity_bit <= 0;
        end else begin
            tx_state <= tx_next;
            tx_done <= 0;
            case (tx_state)
                TX_IDLE: begin
                    tx_out <= 1;
                    tx_busy <= 0;
                    if (tx_start) begin
                        tx_shift <= tx_data;
                        tx_busy <= 1;
                        tx_bit_idx <= 0;
                        tx_parity_bit <= parity_odd ? ~(^tx_data) : (^tx_data);
                    end
                end
                TX_START: begin
                    tx_out <= 0;
                end
                TX_DATA: begin
                    tx_out <= tx_shift[0];
                    if (tx_baud_tick) begin
                        tx_shift <= {1'b0, tx_shift[7:1]};
                        tx_bit_idx <= tx_bit_idx + 1;
                    end
                end
                TX_PARITY: begin
                    tx_out <= tx_parity_bit;
                end
                TX_STOP: begin
                    tx_out <= 1;
                    if (tx_baud_tick) begin
                        tx_done <= 1;
                        tx_busy <= 0;
                    end
                end
            endcase
        end
    end

    always @(*) begin
        case (tx_state)
            TX_IDLE:   tx_next = tx_start ? TX_START : TX_IDLE;
            TX_START:  tx_next = tx_baud_tick ? TX_DATA : TX_START;
            TX_DATA:   tx_next = (tx_baud_tick && tx_bit_idx == 7) ?
                                 (parity_en ? TX_PARITY : TX_STOP) : TX_DATA;
            TX_PARITY: tx_next = tx_baud_tick ? TX_STOP : TX_PARITY;
            TX_STOP:   tx_next = tx_baud_tick ? TX_IDLE : TX_STOP;
            default:   tx_next = TX_IDLE;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_state <= RX_IDLE;
            rx_data <= 0; rx_valid <= 0; rx_error <= 0;
            rx_busy <= 0; rx_bit_idx <= 0; rx_shift <= 0;
            rx_parity_calc <= 0; rx_parity_rcvd <= 0;
        end else begin
            rx_state <= rx_next;
            rx_valid <= 0;
            rx_error <= 0;
            case (rx_state)
                RX_IDLE: begin
                    rx_busy <= 0;
                    rx_bit_idx <= 0;
                    rx_parity_calc <= parity_odd;
                end
                RX_START: begin
                    rx_busy <= 1;
                end
                RX_DATA: begin
                    if (rx_baud_tick) begin
                        rx_shift <= {rx_filtered, rx_shift[7:1]};
                        rx_parity_calc <= rx_parity_calc ^ rx_filtered;
                        rx_bit_idx <= rx_bit_idx + 1;
                    end
                end
                RX_PARITY: begin
                    if (rx_baud_tick)
                        rx_parity_rcvd <= rx_filtered;
                end
                RX_STOP: begin
                    if (rx_baud_tick) begin
                        if (!rx_filtered) begin
                            rx_error <= 1;
                        end else begin
                            rx_data <= rx_shift;
                            rx_valid <= 1;
                        end
                        rx_busy <= 0;
                    end
                end
                RX_ERROR: begin
                    rx_error <= 1;
                    rx_busy <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (rx_state)
            RX_IDLE:   rx_next = (!rx_filtered) ? RX_START : RX_IDLE;
            RX_START:  rx_next = rx_baud_tick ? RX_DATA : RX_START;
            RX_DATA:   rx_next = (rx_baud_tick && rx_bit_idx == 7) ?
                                 (parity_en ? RX_PARITY : RX_STOP) : RX_DATA;
            RX_PARITY: rx_next = rx_baud_tick ? RX_STOP : RX_PARITY;
            RX_STOP:   rx_next = rx_baud_tick ? RX_IDLE : RX_STOP;
            RX_ERROR:  rx_next = RX_IDLE;
            default:   rx_next = RX_IDLE;
        endcase
    end
endmodule