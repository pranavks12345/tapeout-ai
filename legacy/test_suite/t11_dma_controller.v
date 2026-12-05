module dma_controller(
    input clk,
    input rst_n,
    input [1:0] ch_select,
    input start,
    input [15:0] src_addr,
    input [15:0] dst_addr,
    input [7:0] xfer_len,
    input [7:0] mem_rdata,
    output reg [15:0] mem_addr,
    output reg [7:0] mem_wdata,
    output reg mem_rd,
    output reg mem_wr,
    output reg [3:0] irq,
    output reg busy,
    output reg [1:0] active_ch
);
    localparam IDLE     = 4'b0000;
    localparam LOAD_CFG = 4'b0001;
    localparam ARB      = 4'b0010;
    localparam READ     = 4'b0011;
    localparam WAIT_RD  = 4'b0100;
    localparam LATCH    = 4'b0101;
    localparam WRITE    = 4'b0110;
    localparam WAIT_WR  = 4'b0111;
    localparam NEXT     = 4'b1000;
    localparam DONE     = 4'b1001;
    localparam ERROR    = 4'b1010;

    reg [3:0] state, next_state;

    reg [15:0] ch_src [0:3];
    reg [15:0] ch_dst [0:3];
    reg [7:0]  ch_len [0:3];
    reg [7:0]  ch_cnt [0:3];
    reg [3:0]  ch_active;
    reg [3:0]  ch_done;

    reg [7:0] data_buf;
    reg [1:0] arb_winner;
    reg [7:0] bytes_left;
    reg [15:0] cur_src;
    reg [15:0] cur_dst;
    reg [2:0] wait_cnt;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            mem_rd <= 0; mem_wr <= 0;
            mem_addr <= 0; mem_wdata <= 0;
            irq <= 4'b0; busy <= 0;
            active_ch <= 0; data_buf <= 0;
            arb_winner <= 0; bytes_left <= 0;
            cur_src <= 0; cur_dst <= 0;
            wait_cnt <= 0;
            ch_active <= 4'b0; ch_done <= 4'b0;
            ch_src[0] <= 0; ch_src[1] <= 0; ch_src[2] <= 0; ch_src[3] <= 0;
            ch_dst[0] <= 0; ch_dst[1] <= 0; ch_dst[2] <= 0; ch_dst[3] <= 0;
            ch_len[0] <= 0; ch_len[1] <= 0; ch_len[2] <= 0; ch_len[3] <= 0;
            ch_cnt[0] <= 0; ch_cnt[1] <= 0; ch_cnt[2] <= 0; ch_cnt[3] <= 0;
        end else begin
            state <= next_state;
            irq <= 4'b0;
            case (state)
                IDLE: begin
                    mem_rd <= 0; mem_wr <= 0;
                    busy <= 0;
                end
                LOAD_CFG: begin
                    ch_src[ch_select] <= src_addr;
                    ch_dst[ch_select] <= dst_addr;
                    ch_len[ch_select] <= xfer_len;
                    ch_cnt[ch_select] <= 0;
                    ch_active[ch_select] <= 1'b1;
                    ch_done[ch_select] <= 1'b0;
                    busy <= 1;
                end
                ARB: begin
                    if (ch_active[3])      arb_winner <= 2'd3;
                    else if (ch_active[2]) arb_winner <= 2'd2;
                    else if (ch_active[1]) arb_winner <= 2'd1;
                    else                   arb_winner <= 2'd0;
                    active_ch <= arb_winner;
                    cur_src <= ch_src[arb_winner];
                    cur_dst <= ch_dst[arb_winner];
                    bytes_left <= ch_len[arb_winner] - ch_cnt[arb_winner];
                end
                READ: begin
                    mem_addr <= cur_src;
                    mem_rd <= 1;
                    wait_cnt <= 0;
                end
                WAIT_RD: begin
                    mem_rd <= 0;
                    wait_cnt <= wait_cnt + 1;
                end
                LATCH: begin
                    data_buf <= mem_rdata;
                end
                WRITE: begin
                    mem_addr <= cur_dst;
                    mem_wdata <= data_buf;
                    mem_wr <= 1;
                    wait_cnt <= 0;
                end
                WAIT_WR: begin
                    mem_wr <= 0;
                    wait_cnt <= wait_cnt + 1;
                end
                NEXT: begin
                    cur_src <= cur_src + 1;
                    cur_dst <= cur_dst + 1;
                    ch_cnt[arb_winner] <= ch_cnt[arb_winner] + 1;
                    bytes_left <= bytes_left - 1;
                end
                DONE: begin
                    ch_active[arb_winner] <= 1'b0;
                    ch_done[arb_winner] <= 1'b1;
                    irq[arb_winner] <= 1'b1;
                    if (ch_active == (4'b1 << arb_winner))
                        busy <= 0;
                end
                ERROR: begin
                    irq <= 4'b1111;
                    busy <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (state)
            IDLE:     next_state = (start) ? LOAD_CFG : IDLE;
            LOAD_CFG: next_state = ARB;
            ARB:      next_state = (|ch_active) ? READ : IDLE;
            READ:     next_state = WAIT_RD;
            WAIT_RD:  next_state = (wait_cnt >= 2) ? LATCH : WAIT_RD;
            LATCH:    next_state = WRITE;
            WRITE:    next_state = WAIT_WR;
            WAIT_WR:  next_state = (wait_cnt >= 2) ? NEXT : WAIT_WR;
            NEXT:     next_state = (bytes_left <= 1) ? DONE : READ;
            DONE:     next_state = (|ch_active) ? ARB : IDLE;
            ERROR:    next_state = IDLE;
            default:  next_state = IDLE;
        endcase
    end
endmodule