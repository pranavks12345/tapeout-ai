// B3D real_inspired fixture — UART transmitter with 4-state FSM
// (idle / start / data / stop), CLK_DIV-based baud counter, LSB-first
// shift register. Control + datapath. Modelled on standard 8-N-1 UART
// patterns; not copied from any specific vendor RTL.
module uart_tx #(
    parameter int CLK_DIV = 16
) (
    input  logic       clk_i,
    input  logic       rst_ni,
    input  logic       send_i,
    input  logic [7:0] data_i,
    output logic       tx_o,
    output logic       busy_o
);
    typedef enum logic [1:0] {
        S_IDLE  = 2'b00,
        S_START = 2'b01,
        S_DATA  = 2'b10,
        S_STOP  = 2'b11
    } st_e;

    st_e                        st_q;
    logic [$clog2(CLK_DIV)-1:0] cnt_q;
    logic [2:0]                 bit_idx_q;
    logic [7:0]                 shift_q;

    wire tick = (cnt_q == CLK_DIV-1);

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            st_q      <= S_IDLE;
            cnt_q     <= '0;
            bit_idx_q <= '0;
            shift_q   <= '0;
        end else begin
            if (st_q == S_IDLE) begin
                if (send_i) begin
                    st_q    <= S_START;
                    shift_q <= data_i;
                    cnt_q   <= '0;
                end
            end else begin
                cnt_q <= tick ? '0 : (cnt_q + 1'b1);
                if (tick) begin
                    unique case (st_q)
                        S_START: begin
                            st_q      <= S_DATA;
                            bit_idx_q <= '0;
                        end
                        S_DATA: begin
                            if (bit_idx_q == 3'd7) st_q <= S_STOP;
                            else                   bit_idx_q <= bit_idx_q + 1'b1;
                            shift_q <= {1'b0, shift_q[7:1]};
                        end
                        S_STOP:  st_q <= S_IDLE;
                        default: st_q <= S_IDLE;
                    endcase
                end
            end
        end
    end

    always_comb begin
        unique case (st_q)
            S_IDLE:  tx_o = 1'b1;
            S_START: tx_o = 1'b0;
            S_DATA:  tx_o = shift_q[0];
            S_STOP:  tx_o = 1'b1;
            default: tx_o = 1'b1;
        endcase
    end

    assign busy_o = (st_q != S_IDLE);
endmodule
